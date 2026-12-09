document.addEventListener('DOMContentLoaded', () => {
  const filterInput = document.querySelector('#filter-input');
  const projectCards = document.querySelectorAll('.card');
  const projectCount = document.querySelector('#project-count');
  const projectsButton = document.querySelector('.button--primary');

  if (projectsButton) {
    projectsButton.addEventListener('click', () => {
      window.location.hash = 'projects';
    });
  }

  if (filterInput && projectCount) {
    const totalProjects = projectCards.length;

    const updateFilter = () => {
      const query = filterInput.value;
      let visibleCount = 0;
      const visibleTitles = [];

      projectCards.forEach((card) => {
        const titleElement = card.querySelector('h2');
        const titleText = titleElement ? titleElement.textContent : card.textContent;

        const matches = titleText.toLowerCase().includes(query.toLowerCase());
        card.classList.toggle('is-hidden', !matches);

        if (matches) {
          visibleCount++;
          if (titleElement) {
            visibleTitles.push(titleElement.textContent.trim());
          }
        }
      });

      projectCount.textContent = `Showing ${visibleCount} of ${totalProjects} projects`;
      console.log(`(${visibleTitles.length})`, visibleTitles);
    };

    filterInput.addEventListener('input', updateFilter);
    updateFilter();
  }

  // Handle Upvotes
  document.querySelectorAll('.card').forEach((card) => {
    const upvoteButton = card.querySelector('.upvote-btn');
    const likeCount = card.querySelector('.like-count');

    if (!upvoteButton || !likeCount) return;

    upvoteButton.addEventListener('click', async () => {
      const projectId = card.dataset.projectId;

      try {
        const response = await fetch(`/api/projects/${projectId}/upvote`, {
          method: 'POST',
        });
        if (!response.ok) {
          throw new Error(`Upvote request failed with status ${response.status}`);
        }

        const result = await response.json();
        likeCount.textContent = result.likes;
      } catch (error) {
        console.error('Unable to upvote project:', error);
      }
    });
  });

  // Handle Adding a New Project over the Network (Part 5 Stretch)
  const newTitleInput = document.querySelector('#new-title');
  const addProjectBtn = newTitleInput ? newTitleInput.nextElementSibling : null;

  if (newTitleInput && addProjectBtn) {
    addProjectBtn.addEventListener('click', async () => {
      const title = newTitleInput.value.trim();

      try {
        const response = await fetch('/api/projects', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ title }),
        });

        if (response.status === 201) {
          window.location.reload();
        } else {
          console.error('Server rejected project creation with status:', response.status);
        }
      } catch (error) {
        console.error('Network error while creating project:', error);
      }
    });
  }
  const smartCreateBtn = document.getElementById('smart-create-btn');
  if (smartCreateBtn) {
    smartCreateBtn.addEventListener('click', async () => {
      const notesInput = document.getElementById('smart-notes');
      const notes = notesInput ? notesInput.value : '';
      const originalLabel = smartCreateBtn.textContent;
      smartCreateBtn.disabled = true;
      smartCreateBtn.textContent = 'Creating...';

      try {
        const response = await fetch('/api/projects/smart', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notes }),
          signal: AbortSignal.timeout(35000),
        });

        if (response.ok) {
          location.reload();
        } else {
          const error = await response.json();
          alert(error.error || 'Failed to smart create project');
        }
      } catch (error) {
        console.error('Error creating project from notes:', error);
        if (error.name === 'TimeoutError') {
          alert('Smart Create timed out. Please try again.');
        } else {
          alert('An error occurred while connecting to the server.');
        }
      } finally {
        smartCreateBtn.disabled = false;
        smartCreateBtn.textContent = originalLabel;
      }
    });
  }

  const githubImportForm = document.querySelector('#github-import-form');
  const githubImportButton = document.querySelector('#github-import-button');
  const githubImportStatus = document.querySelector('#github-import-status');
  const githubDraftPanel = document.querySelector('#github-draft-panel');
  const githubDraftForm = document.querySelector('#github-draft-form');
  const githubDraftRepository = document.querySelector('#github-draft-repository');
  const githubDraftTitle = document.querySelector('#github-draft-name');
  const githubDraftSummary = document.querySelector('#github-draft-summary');
  const githubDraftTechnologies = document.querySelector('#github-draft-technologies');
  const githubDraftFeedback = document.querySelector('#github-draft-feedback');
  const githubRefineButton = document.querySelector('#github-refine-button');
  const githubRefineBlindButton = document.querySelector('#github-refine-blind-button');
  const githubSaveButton = document.querySelector('#github-save-button');
  let githubSessionId = null;

  const refineGithubDraft = async (endpoint, button) => {
    if (!githubSessionId) {
      githubImportStatus.textContent = 'Import a repository and create a draft before refining it.';
      return;
    }

    button.disabled = true;
    githubImportStatus.textContent = 'Refining project draft...';
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: githubSessionId,
          title: githubDraftTitle.value.trim(),
          summary: githubDraftSummary.value.trim(),
          technologies: githubDraftTechnologies.value.trim(),
          feedback: githubDraftFeedback.value.trim(),
        }),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || 'Unable to refine the project draft.');
      }

      const result = await response.json();
      const draft = result.draft || result;
      if (typeof draft.title === 'string') {
        githubDraftTitle.value = draft.title;
      }
      if (typeof draft.summary === 'string') {
        githubDraftSummary.value = draft.summary;
      }
      if (Array.isArray(draft.technologies)) {
        githubDraftTechnologies.value = draft.technologies.join(', ');
      } else if (typeof draft.technologies === 'string') {
        githubDraftTechnologies.value = draft.technologies;
      }
      githubImportStatus.textContent = 'Project draft updated. Review it before saving.';
    } catch (error) {
      githubImportStatus.textContent = error.message || 'Unable to refine the project draft.';
    } finally {
      button.disabled = false;
    }
  };

  if (githubRefineButton && githubRefineBlindButton && githubImportStatus) {
    githubRefineButton.addEventListener('click', () => {
      return refineGithubDraft('/api/projects/git-refine', githubRefineButton);
    });
    githubRefineBlindButton.addEventListener('click', () => {
      return refineGithubDraft('/api/projects/git-refine-blind', githubRefineBlindButton);
    });
  }

  if (githubImportForm && githubImportButton && githubImportStatus && githubDraftPanel) {
    githubImportForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      githubImportButton.disabled = true;
      githubImportStatus.textContent = 'Fetching the repository README and creating a draft...';
      githubDraftPanel.classList.add('is-hidden');
      githubSessionId = null;

      try {
        const importResponse = await fetch('/api/github/import', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            repository: document.querySelector('#github-repository').value.trim(),
          }),
        });
        if (!importResponse.ok) {
          const error = await importResponse.json();
          throw new Error(error.error || 'Unable to import that repository.');
        }

        const imported = await importResponse.json();
        githubSessionId = imported.session_id;
        const draftResponse = await fetch('/api/github/draft', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: githubSessionId }),
        });
        if (!draftResponse.ok) {
          const error = await draftResponse.json();
          throw new Error(error.error || 'Unable to create a project draft.');
        }

        const result = await draftResponse.json();
        githubDraftRepository.textContent = `Imported from ${imported.repository}`;
        githubDraftTitle.value = result.draft.title;
        githubDraftSummary.value = result.draft.summary;
        githubDraftTechnologies.value = result.draft.technologies.join(', ');
        githubDraftPanel.classList.remove('is-hidden');
        githubImportStatus.textContent = imported.truncated
          ? 'README loaded (capped to 12,000 characters). Review the generated draft before saving.'
          : 'README loaded. Review the generated draft before saving.';
      } catch (error) {
        githubImportStatus.textContent = error.message || 'Unable to import this repository.';
      } finally {
        githubImportButton.disabled = false;
      }
    });
  }

  if (githubDraftForm && githubSaveButton && githubImportStatus) {
    githubDraftForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!githubSessionId) {
        githubImportStatus.textContent = 'Import a repository and create a draft before saving.';
        return;
      }

      githubSaveButton.disabled = true;
      githubImportStatus.textContent = 'Saving project...';
      try {
        const response = await fetch('/api/github/save', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            session_id: githubSessionId,
            title: githubDraftTitle.value.trim(),
            summary: githubDraftSummary.value.trim(),
            technologies: githubDraftTechnologies.value.trim(),
          }),
        });
        if (!response.ok) {
          const error = await response.json();
          throw new Error(error.error || 'Unable to save the project.');
        }

        await response.json();
        window.location.reload();
      } catch (error) {
        githubImportStatus.textContent = error.message || 'Unable to save the project.';
      } finally {
        githubSaveButton.disabled = false;
      }
    });
  }
});
