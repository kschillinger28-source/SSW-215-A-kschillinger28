import json
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError

from ai_service import (
    AIProviderError,
    AIRefusalError,
    GitHubSessionNotFound,
    ProjectExtraction,
    create_github_project_draft,
    create_github_session,
    delete_github_session,
    extract_project_from_notes,
    get_github_session,
    refine_github_project_draft,
)
from github_service import (
    GitHubReadmeNotFound,
    GitHubUnavailable,
    InvalidGitHubRepository,
    fetch_repository_readme,
)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///portfolio.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Author(db.Model):
    __tablename__ = "authors"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    projects = db.relationship("Project", backref="author")


class Project(db.Model):
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False, unique=True)
    description = db.Column(db.String(500), nullable=False, default="")
    summary = db.Column(db.String(500), nullable=False, default="")          # Added for Lab 9
    technologies = db.Column(db.String(200), nullable=False, default="")    # Added for Lab 9
    likes = db.Column(db.Integer, default=0)
    author_id = db.Column(db.Integer, db.ForeignKey("authors.id"), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "summary": self.summary,
            "technologies": self.technologies,
            "likes": self.likes,
            "author": self.author.name,
        }


def init_seed_data():
    if Project.query.first() is not None:
        return

    author = Author(name="Kurt Schillinger")
    seed_file = Path(__file__).parent / "projects_seed.json"
    if seed_file.exists():
        with seed_file.open("r", encoding="utf-8") as file:
            seed_projects = json.load(file)

        db.session.add(author)
        for seed in seed_projects:
            db.session.add(Project(
                title=seed["title"].strip(),
                description=seed.get("description", ""),
                summary=seed.get("summary", ""),
                technologies=seed.get("technologies", ""),
                likes=seed.get("likes", 0),
                author=author,
            ))

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()


with app.app_context():
    db.create_all()
    init_seed_data()


@app.get("/")
def index():
    projects = Project.query.order_by(Project.id).all()
    return render_template("index.html", projects=projects)


@app.get("/assets/<path:filename>")
def assets(filename):
    return send_from_directory(Path(__file__).parent / "assets", filename)


@app.get("/api/projects")
def get_projects():
    projects = Project.query.order_by(Project.id).all()
    return jsonify([project.to_dict() for project in projects]), 200


@app.post("/api/projects")
def create_project():
    data = request.get_json(silent=True)
    title = data.get("title", "").strip() if data else ""
    if not title:
        return jsonify({"error": "Invalid or missing title"}), 400

    author = Author.query.first()
    if author is None:
        return jsonify({"error": "No author is available"}), 400

    new_project = Project(
        title=title,
        description=data.get("description", "").strip(),
        summary=data.get("summary", "").strip(),
        technologies=data.get("technologies", "").strip(),
        likes=0,
        author=author,
    )
    db.session.add(new_project)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "A project with that title already exists"}), 400

    return jsonify(new_project.to_dict()), 201


@app.post("/api/projects/smart")
def smart_create_project():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    notes = data.get("notes", "")
    if not isinstance(notes, str):
        return jsonify({"error": "Notes must be text."}), 400
    notes = notes.strip()

    # Enforce invariant: Notes shorter than 20 characters must be rejected with 400
    if len(notes) < 20:
        return jsonify({"error": "Notes must be at least 20 characters long."}), 400

    try:
        extracted = extract_project_from_notes(notes)
    except AIRefusalError as error:
        return jsonify({"error": str(error)}), 422
    except AIProviderError as error:
        return jsonify({"error": str(error)}), 503

    author = Author.query.first()
    if author is None:
        return jsonify({"error": "No author is available"}), 400

    tech_str = (
        ", ".join(extracted.technologies)
        if isinstance(extracted.technologies, list)
        else extracted.technologies
    )
    new_project = Project(
        title=extracted.title,
        description=notes,
        summary=extracted.summary,
        technologies=tech_str,
        likes=0,
        author=author,
    )
    db.session.add(new_project)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "A project with that title already exists"}), 400

    return jsonify(new_project.to_dict()), 201


@app.post("/api/github/import")
def import_github_repository():
    data = request.get_json(silent=True)
    repository = data.get("repository", "") if isinstance(data, dict) else ""
    if not isinstance(repository, str) or not repository.strip():
        return jsonify({"error": "A GitHub repository URL is required."}), 400

    try:
        imported = fetch_repository_readme(repository)
    except InvalidGitHubRepository as error:
        return jsonify({"error": str(error)}), 400
    except GitHubReadmeNotFound as error:
        return jsonify({"error": str(error)}), 404
    except GitHubUnavailable as error:
        return jsonify({"error": str(error)}), 503

    session_id = create_github_session(imported.repository, imported.content)
    return jsonify({
        "session_id": session_id,
        "repository": imported.repository,
        "readme": imported.content,
        "truncated": imported.truncated,
    }), 200


@app.post("/api/github/draft")
def create_github_draft():
    data = request.get_json(silent=True)
    session_id = data.get("session_id", "") if isinstance(data, dict) else ""
    if not isinstance(session_id, str) or not session_id:
        return jsonify({"error": "An import session is required."}), 400

    try:
        draft = create_github_project_draft(session_id)
    except GitHubSessionNotFound as error:
        return jsonify({"error": str(error)}), 404
    except AIRefusalError as error:
        return jsonify({"error": str(error)}), 422
    except AIProviderError as error:
        return jsonify({"error": str(error)}), 503

    return jsonify({
        "session_id": session_id,
        "draft": draft.model_dump(),
    }), 200


def _refine_github_draft(include_history):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A project draft and feedback are required."}), 400

    session_id = data.get("session_id")
    feedback = data.get("feedback")
    if not isinstance(session_id, str) or not session_id:
        return jsonify({"error": "An import session is required."}), 400
    if not isinstance(feedback, str) or not feedback.strip():
        return jsonify({"error": "Feedback must not be empty."}), 400

    session = get_github_session(session_id)
    if session is None:
        return jsonify({"error": "The import session expired. Import the repository again."}), 404
    if session.draft is None:
        return jsonify({"error": "Create a draft before refining it."}), 400

    title = data.get("title", session.draft.title)
    summary = data.get("summary", session.draft.summary)
    technologies = data.get("technologies", session.draft.technologies)
    if isinstance(technologies, str):
        technologies = [item.strip() for item in technologies.split(",") if item.strip()]
    if (
        not isinstance(title, str)
        or not isinstance(summary, str)
        or not isinstance(technologies, list)
        or not all(isinstance(item, str) for item in technologies)
    ):
        return jsonify({"error": "The project draft fields are invalid."}), 400

    try:
        current_draft = ProjectExtraction(
            title=title.strip(),
            summary=summary.strip(),
            technologies=technologies,
        )
    except ValueError:
        return jsonify({"error": "The project draft fields are invalid."}), 400

    try:
        draft = refine_github_project_draft(
            session_id,
            feedback.strip(),
            current_draft,
            include_history=include_history,
        )
    except GitHubSessionNotFound as error:
        return jsonify({"error": str(error)}), 404
    except AIRefusalError as error:
        return jsonify({"error": str(error)}), 422
    except AIProviderError as error:
        return jsonify({"error": str(error)}), 503

    return jsonify({"session_id": session_id, "draft": draft.model_dump()}), 200


@app.route('/api/projects/git-refine', methods=['POST'])
def refine_github_draft():
    return _refine_github_draft(include_history=True)


@app.route('/api/projects/git-refine-blind', methods=['POST'])
def refine_github_draft_blind():
    return _refine_github_draft(include_history=False)


@app.post("/api/github/save")
def save_github_draft():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A project draft is required."}), 400

    session_id = data.get("session_id", "")
    if not isinstance(session_id, str) or not session_id:
        return jsonify({"error": "An import session is required."}), 400

    session = get_github_session(session_id)
    if session is None:
        return jsonify({"error": "The import session expired. Import the repository again."}), 404
    if session.draft is None:
        return jsonify({"error": "Create a draft before saving the project."}), 400

    title = data.get("title", session.draft.title)
    summary = data.get("summary", session.draft.summary)
    technologies = data.get("technologies", session.draft.technologies)
    if isinstance(technologies, list) and all(isinstance(item, str) for item in technologies):
        technologies = ", ".join(item.strip() for item in technologies if item.strip())

    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
        return jsonify({"error": "Project title must be between 1 and 120 characters."}), 400
    if not isinstance(summary, str) or len(summary.strip()) > 500:
        return jsonify({"error": "Project summary must be 500 characters or fewer."}), 400
    if not isinstance(technologies, str) or len(technologies.strip()) > 200:
        return jsonify({"error": "Technologies must be 200 characters or fewer."}), 400

    author = Author.query.first()
    if author is None:
        return jsonify({"error": "No author is available"}), 400

    new_project = Project(
        title=title.strip(),
        description=session.readme[:500],
        summary=summary.strip(),
        technologies=technologies.strip(),
        likes=0,
        author=author,
    )
    db.session.add(new_project)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "A project with that title already exists"}), 400

    result = new_project.to_dict()
    delete_github_session(session_id)
    return jsonify(result), 201


@app.post("/api/projects/<int:project_id>/upvote")
def upvote_project(project_id):
    project = db.session.get(Project, project_id)
    if project is None:
        return jsonify({"error": "Project not found"}), 404

    project.likes += 1
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Unable to update project likes"}), 400

    return jsonify({"likes": project.likes})


if __name__ == "__main__":
    app.run(debug=True, port=5050)