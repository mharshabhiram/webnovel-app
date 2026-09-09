/* NovelForge — Frontend JS */

let selectedFormat = 'epub';
let pollInterval = null;

// Format toggle
document.querySelectorAll('.fmt-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.fmt-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedFormat = btn.dataset.fmt;
  });
});

async function startConversion() {
  const url = document.getElementById('novel-url').value.trim();
  if (!url) {
    shakeInput();
    return;
  }

  const maxChapters = document.getElementById('chapter-limit').value;
  const includeImages = document.getElementById('include-images').checked;

  // Update UI
  document.getElementById('forge-btn').disabled = true;
  showSection('progress');
  updateProgress(5, 'Sending request...', 'Pending');

  try {
    const res = await fetch('/convert', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url,
        format: selectedFormat,
        include_images: includeImages,
        max_chapters: maxChapters ? parseInt(maxChapters) : null,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      showError(err.detail || 'Server error. Please try again.');
      return;
    }

    const job = await res.json();
    pollJobStatus(job.job_id);
  } catch (err) {
    showError('Network error: ' + err.message);
  }
}

function pollJobStatus(jobId) {
  let failCount = 0;
  pollInterval = setInterval(async () => {
    try {
      const res = await fetch(`/status/${jobId}`);
      if (!res.ok) { failCount++; if (failCount > 5) { clearPoll(); showError('Lost connection to server.'); } return; }

      const job = await res.json();
      failCount = 0;

      updateProgress(job.progress, job.message, capitalise(job.status));

      if (job.novel_title) {
        document.getElementById('novel-info-display').textContent = job.novel_title;
      }

      if (job.chapters_found) {
        const el = document.getElementById('chapter-counter');
        el.style.display = 'flex';
        document.getElementById('chapter-count-text').textContent =
          `${job.chapters_found} chapter${job.chapters_found !== 1 ? 's' : ''} found`;
      }

      if (job.status === 'done') {
        clearPoll();
        showDownload(job);
      } else if (job.status === 'error') {
        clearPoll();
        showError(job.message);
      }
    } catch (e) {
      failCount++;
    }
  }, 1200);
}

function updateProgress(pct, message, badge) {
  document.getElementById('progress-bar').style.width = pct + '%';
  if (message) document.getElementById('progress-message').textContent = message;
  if (badge) document.getElementById('status-badge').textContent = badge;
}

function showDownload(job) {
  showSection('download');
  document.getElementById('download-title').textContent = `${job.novel_title || 'Your book'} is ready!`;
  document.getElementById('download-subtitle').textContent =
    `${job.chapters_found || '?'} chapters • ${selectedFormat.toUpperCase()} format`;
  const link = document.getElementById('download-link');
  link.href = job.download_url;
  link.setAttribute('download', '');
  link.querySelector('span:first-child').textContent = `Download ${selectedFormat.toUpperCase()}`;
}

function showError(msg) {
  showSection('error');
  document.getElementById('error-message').textContent = msg;
  document.getElementById('forge-btn').disabled = false;
}

function showSection(which) {
  ['progress', 'download', 'error'].forEach(s => {
    document.getElementById(`${s}-section`).style.display = (s === which) ? 'block' : 'none';
  });
  if (which !== 'progress') {
    document.querySelector('.form-section').style.display = which === 'error' ? 'block' : 'none';
  }
}

function resetForm() {
  clearPoll();
  document.getElementById('forge-btn').disabled = false;
  document.querySelector('.form-section').style.display = 'block';
  ['progress', 'download', 'error'].forEach(s => {
    document.getElementById(`${s}-section`).style.display = 'none';
  });
  document.getElementById('novel-url').value = '';
  document.getElementById('chapter-limit').value = '';
  document.getElementById('progress-bar').style.width = '0%';
  document.getElementById('novel-info-display').textContent = '';
  document.getElementById('chapter-counter').style.display = 'none';
}

function clearPoll() {
  if (pollInterval) { clearInterval(pollInterval); pollInterval = null; }
}

function capitalise(str) {
  return str ? str.charAt(0).toUpperCase() + str.slice(1) : '';
}

function shakeInput() {
  const wrap = document.querySelector('.url-input-wrap');
  wrap.style.animation = 'none';
  wrap.offsetHeight; // reflow
  wrap.style.animation = 'shake 0.4s ease';
  setTimeout(() => wrap.style.animation = '', 400);
}

// Inline shake keyframe
const style = document.createElement('style');
style.textContent = `@keyframes shake {
  0%,100%{transform:translateX(0)} 20%{transform:translateX(-6px)} 40%{transform:translateX(6px)}
  60%{transform:translateX(-4px)} 80%{transform:translateX(4px)}
}`;
document.head.appendChild(style);

// Allow Enter key on URL input
document.getElementById('novel-url').addEventListener('keydown', e => {
  if (e.key === 'Enter') startConversion();
});
