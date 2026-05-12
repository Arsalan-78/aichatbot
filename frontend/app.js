// Same origin when UI is served by FastAPI (Docker / cloud). Live Server (port 5500) still talks to :8000.
const API_BASE = (() => {
  const params = new URLSearchParams(window.location.search);
  const override = params.get('api');
  if (override) return override.replace(/\/$/, '');
  const host = window.location.hostname;
  const port = window.location.port;
  if ((host === 'localhost' || host === '127.0.0.1') && port === '5500') {
    return 'http://127.0.0.1:8000';
  }
  return window.location.origin;
})();

// Grab DOM elements so we can update the UI.
const pdfFileInput = document.getElementById('pdfFile');
const uploadBtn = document.getElementById('uploadBtn');
const uploadStatus = document.getElementById('uploadStatus');
const uploadedFilesContainer = document.getElementById('uploadedFiles');
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const agentToggle = document.getElementById('agentToggle');
const chatArea = document.getElementById('chatArea');
const clearBtn = document.getElementById('clearBtn');
const workflowFocus = document.getElementById('workflowFocus');
const webhookUrl = document.getElementById('webhookUrl');
const slackWebhookUrl = document.getElementById('slackWebhookUrl');
const sheetWebhookUrl = document.getElementById('sheetWebhookUrl');
const workflowNotify = document.getElementById('workflowNotify');
const workflowNotifySlack = document.getElementById('workflowNotifySlack');
const workflowNotifyEmail = document.getElementById('workflowNotifyEmail');
const workflowNotifySheet = document.getElementById('workflowNotifySheet');
const workflowBtn = document.getElementById('workflowBtn');
const workflowStatus = document.getElementById('workflowStatus');

// Track whether at least one PDF is uploaded and ready.
let pdfUploaded = false;
// Load chat history from localStorage if it exists.
let chatHistory = JSON.parse(localStorage.getItem('chatHistory')) || [];

function saveChatHistory() {
  // Save the full chat history array to localStorage.
  localStorage.setItem('chatHistory', JSON.stringify(chatHistory));
}

function loadChatHistory() {
  // Recreate chat messages from localStorage when page loads.
  if (chatHistory.length > 0) {
    chatArea.innerHTML = '';
    chatHistory.forEach(msg => {
      if (msg.role === 'source' && typeof msg.text === 'string') {
        // Old history format: source stored as simple text.
        appendMessage(msg.text, 'source', false);
      } else if (msg.role === 'source' && Array.isArray(msg.sources)) {
        // New history format: source stored as structured objects.
        appendSource(msg.sources, false);
      } else if (
        (msg.role === 'agent-steps' || msg.role === 'workflow-steps') &&
        Array.isArray(msg.steps)
      ) {
        appendAgentSteps(msg.steps, false, { title: msg.title });
      } else {
        appendMessage(msg.text, msg.role, false);
      }
    });
  }
}

function appendMessage(text, role, save = true) {
  // Add a chat bubble to the UI.
  if (save) {
    chatHistory.push({ text, role });
    saveChatHistory();
  }

  const message = document.createElement('div');
  message.className = `message ${role}`;
  message.innerText = text;
  chatArea.appendChild(message);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function appendSource(sources, save = true) {
  // Render the source button list below the bot answer.
  if (!sources || sources.length === 0) return;

  const sourceContainer = document.createElement('div');
  sourceContainer.className = 'source-container';

  const sourceLabel = document.createElement('div');
  sourceLabel.className = 'source-label';
  sourceLabel.innerText = 'Sources:';
  sourceContainer.appendChild(sourceLabel);

  const sourceButtons = document.createElement('div');
  sourceButtons.className = 'source-buttons';

  sources.forEach(source => {
    // Create one button for each source page.
    const button = document.createElement('button');
    button.className = 'source-button';
    button.innerHTML = `📄 ${source.pdf_name} (Page ${source.page})`;
    button.addEventListener('click', () => showSourceModal(source));
    sourceButtons.appendChild(button);
  });

  sourceContainer.appendChild(sourceButtons);
  chatArea.appendChild(sourceContainer);

  if (save) {
    // Save the source objects to history for persistence.
    chatHistory.push({ sources: sources, role: 'source' });
    saveChatHistory();
  }
}

function appendAgentSteps(steps, save = true, options = {}) {
  // Display reasoning steps (agent or Day 18 automation workflow).
  if (!steps || steps.length === 0) return;

  const title = options.title ?? 'Agent reasoning steps:';
  const historyRole = options.historyRole ?? 'agent-steps';

  const stepContainer = document.createElement('div');
  stepContainer.className = 'agent-steps';

  const stepTitle = document.createElement('div');
  stepTitle.className = 'source-label';
  stepTitle.innerText = title;
  stepContainer.appendChild(stepTitle);

  steps.forEach((step, index) => {
    const stepItem = document.createElement('div');
    stepItem.className = 'agent-step';

    let metaHtml = '';
    if (step.results_count !== undefined) {
      metaHtml += `<div class="agent-step-meta">Results: ${step.results_count}</div>`;
    }
    if (step.chunk_count !== undefined) {
      metaHtml += `<div class="agent-step-meta">Chunks retrieved: ${step.chunk_count}</div>`;
    }
    if (step.k !== undefined) {
      metaHtml += `<div class="agent-step-meta">top-k: ${step.k}</div>`;
    }
    if (step.routing) {
      metaHtml += `<div class="agent-step-meta">Routing: ${sanitizeHTML(step.routing)}</div>`;
    }
    if (step.chosen_tool) {
      metaHtml += `<div class="agent-step-meta">Tool: ${sanitizeHTML(step.chosen_tool)}</div>`;
    }
    if (step.tool && !step.chosen_tool && step.tool !== 'router') {
      metaHtml += `<div class="agent-step-meta">Tool: ${sanitizeHTML(step.tool)}</div>`;
    }

    let previewsHtml = '';
    if (Array.isArray(step.chunk_previews) && step.chunk_previews.length > 0) {
      const items = step.chunk_previews.map(p => `<li>${sanitizeHTML(p)}</li>`).join('');
      previewsHtml = `<div class="agent-chunk-previews"><div class="agent-step-meta">Retrieved snippets:</div><ul>${items}</ul></div>`;
    }

    stepItem.innerHTML = `
      <strong>Step ${index + 1}:</strong> ${sanitizeHTML(step.description)}
      ${metaHtml}
      ${previewsHtml}
    `;
    stepContainer.appendChild(stepItem);
  });

  chatArea.appendChild(stepContainer);

  if (save) {
    chatHistory.push({ steps: steps, role: historyRole, title });
    saveChatHistory();
  }
}

function sanitizeHTML(text) {
  // Prevent HTML from breaking the modal or injecting unsafe content.
  const div = document.createElement('div');
  div.textContent = text || '';
  return div.innerHTML.replace(/\n/g, '<br />');
}

function closeSourceModal() {
  // Remove the modal overlay from the page.
  const overlay = document.getElementById('sourceModalOverlay');
  if (overlay) overlay.remove();
}

function showSourceModal(source) {
  // Show the source details popup when a source button is clicked.
  closeSourceModal();

  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.id = 'sourceModalOverlay';

  const modal = document.createElement('div');
  modal.className = 'modal-content';
  modal.innerHTML = `
    <div class="modal-header">
      <h3>${sanitizeHTML(source.pdf_name)} - Page ${sanitizeHTML(String(source.page))}</h3>
      <button class="modal-close" aria-label="Close modal">&times;</button>
    </div>
    <div class="modal-body">
      <div class="source-text">
        <h4>Source excerpt</h4>
        <div class="source-text-content">${sanitizeHTML(source.text || 'No excerpt available.')}</div>
      </div>
      <div class="modal-actions">
        <button class="view-pdf-btn">View PDF</button>
        <button class="close-modal-btn">Close</button>
      </div>
    </div>
  `;

  overlay.appendChild(modal);
  document.body.appendChild(overlay);

  const closeButtons = modal.querySelectorAll('.modal-close, .close-modal-btn');
  closeButtons.forEach(btn => btn.addEventListener('click', closeSourceModal));

  overlay.addEventListener('click', event => {
    if (event.target === overlay) closeSourceModal();
  });

  const viewPdfBtn = modal.querySelector('.view-pdf-btn');
  if (viewPdfBtn) {
    viewPdfBtn.addEventListener('click', () => {
      const pdfUrl = `${API_BASE}/pdf/${encodeURIComponent(source.pdf_name)}`;
      window.open(pdfUrl, '_blank');
    });
  }
}

function showTypingIndicator() {
  // Show a small typing animation while waiting for the backend answer.
  hideTypingIndicator();
  const typing = document.createElement('div');
  typing.className = 'typing';
  typing.id = 'typingIndicator';
  typing.innerHTML = `
    <span>AI is thinking</span>
    <div class="typing-dots">
      <div class="dot"></div>
      <div class="dot"></div>
      <div class="dot"></div>
    </div>
  `;
  chatArea.appendChild(typing);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function hideTypingIndicator() {
  const typing = document.getElementById('typingIndicator');
  if (typing) typing.remove();
}

function setAutomationInputsEnabled(enabled) {
  if (!workflowBtn) return;
  workflowFocus.disabled = !enabled;
  webhookUrl.disabled = !enabled;
  if (slackWebhookUrl) slackWebhookUrl.disabled = !enabled;
  if (sheetWebhookUrl) sheetWebhookUrl.disabled = !enabled;
  workflowNotify.disabled = !enabled;
  if (workflowNotifySlack) workflowNotifySlack.disabled = !enabled;
  if (workflowNotifyEmail) workflowNotifyEmail.disabled = !enabled;
  if (workflowNotifySheet) workflowNotifySheet.disabled = !enabled;
  workflowBtn.disabled = !enabled;
}

async function runWorkflowSummary() {
  if (!pdfUploaded) return;
  workflowStatus.innerText = 'Running workflow...';
  workflowBtn.disabled = true;
  const focus = workflowFocus.value.trim();
  const notify = workflowNotify.checked;
  const wh = webhookUrl.value.trim();
  const notifySlack = workflowNotifySlack && workflowNotifySlack.checked;
  const notifyEmail = workflowNotifyEmail && workflowNotifyEmail.checked;
  const notifySheet = workflowNotifySheet && workflowNotifySheet.checked;
  const slackWh = slackWebhookUrl ? slackWebhookUrl.value.trim() : '';
  const sheetWh = sheetWebhookUrl ? sheetWebhookUrl.value.trim() : '';
  try {
    const body = {
      focus: focus || null,
      notify,
      webhook_url: wh || null,
      notify_slack: notifySlack,
      slack_webhook_url: slackWh || null,
      notify_email: notifyEmail,
      notify_sheet: notifySheet,
      sheet_webhook_url: sheetWh || null,
    };
    const response = await fetch(`${API_BASE}/workflow/summary`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = data.detail;
      const msg =
        typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
            ? detail.map(d => d.msg || JSON.stringify(d)).join('; ')
            : `HTTP ${response.status}`;
      workflowStatus.innerText = msg;
      appendMessage(`Workflow error: ${msg}`, 'bot');
      return;
    }

    if (data.error) {
      appendMessage(data.error, 'bot');
      workflowStatus.innerText = 'No summary — see chat above.';
    } else if (data.answer) {
      appendMessage(data.answer, 'bot');
      const hasNotifs =
        data.notifications &&
        typeof data.notifications === 'object' &&
        Object.keys(data.notifications).length > 0;
      workflowStatus.innerText = hasNotifs || data.notification
        ? 'Summary ready; notifications attempted.'
        : 'Summary ready.';
    }

    if (data.sources && data.sources.length > 0) {
      appendSource(data.sources);
    }
    if (data.automation_steps && data.automation_steps.length > 0) {
      appendAgentSteps(data.automation_steps, true, {
        title: 'Automation workflow steps:',
        historyRole: 'workflow-steps',
      });
    }

    if (data.notifications && typeof data.notifications === 'object') {
      Object.entries(data.notifications).forEach(([key, n]) => {
        if (!n) return;
        let line;
        if (n.ok) {
          if (n.status_code !== undefined) {
            line = `${key}: OK (HTTP ${n.status_code})`;
          } else if (n.recipients !== undefined) {
            line = `${key}: OK (${n.recipients} recipient(s))`;
          } else {
            line = `${key}: OK`;
          }
        } else {
          line = `${key}: failed — ${n.error || ''}${n.detail ? ': ' + n.detail : ''}`;
        }
        appendMessage(line.trim(), 'bot');
      });
    } else if (data.notification) {
      const n = data.notification;
      const line = n.ok
        ? `Webhook: OK (HTTP ${n.status_code})`
        : `Webhook: failed — ${n.error}${n.detail ? ': ' + n.detail : ''}`;
      appendMessage(line, 'bot');
    }
  } catch (error) {
    workflowStatus.innerText = 'Request failed — is the backend running?';
    console.error(error);
    appendMessage('Workflow request failed. Check console / backend.', 'bot');
  } finally {
    if (pdfUploaded) {
      workflowBtn.disabled = false;
    }
  }
}

function renderUploadedPdfs(pdfNames) {
  // Show the list of uploaded PDFs in the sidebar.
  uploadedFilesContainer.innerHTML = '';
  if (!pdfNames || pdfNames.length === 0) {
    uploadedFilesContainer.innerHTML = '<p class="status">No PDFs uploaded yet.</p>';
    return;
  }

  pdfNames.forEach(name => {
    const item = document.createElement('div');
    item.className = 'uploaded-file-item';

    const label = document.createElement('span');
    label.className = 'uploaded-file-name';
    label.innerText = name;

    const removeBtn = document.createElement('button');
    removeBtn.className = 'remove-pdf-btn';
    removeBtn.innerText = 'Remove';
    removeBtn.addEventListener('click', () => removePdf(name));

    item.appendChild(label);
    item.appendChild(removeBtn);
    uploadedFilesContainer.appendChild(item);
  });
}

async function fetchUploadedPdfs() {
  // Query the backend for the current uploaded PDF names.
  try {
    const response = await fetch(`${API_BASE}/uploaded-pdfs`);
    if (!response.ok) {
      throw new Error(`Failed to load uploaded PDFs: ${response.status}`);
    }

    const data = await response.json();
    renderUploadedPdfs(data.uploaded_pdfs || []);
    pdfUploaded = data.pdf_ready;
    questionInput.disabled = !pdfUploaded;
    sendBtn.disabled = !pdfUploaded;
    setAutomationInputsEnabled(pdfUploaded);
  } catch (error) {
    console.error(error);
  }
}

async function removePdf(pdfName) {
  // Delete a PDF from the backend and update the UI.
  uploadStatus.innerText = `Removing ${pdfName}...`;
  try {
    const response = await fetch(`${API_BASE}/uploaded-pdf/${encodeURIComponent(pdfName)}`, {
      method: 'DELETE',
    });

    if (!response.ok) {
      throw new Error(`Delete failed: ${response.status}`);
    }

    const data = await response.json();
    renderUploadedPdfs(data.uploaded_pdfs || []);
    uploadStatus.innerText = data.message || `${pdfName} removed.`;
    pdfUploaded = data.uploaded_pdfs.length > 0;
    questionInput.disabled = !pdfUploaded;
    sendBtn.disabled = !pdfUploaded;
    setAutomationInputsEnabled(pdfUploaded);
  } catch (error) {
    uploadStatus.innerText = `Failed to remove ${pdfName}.`;
    console.error(error);
  }
}

async function uploadPdf() {
  // Upload selected PDF files to the backend.
  const files = pdfFileInput.files;
  if (!files || files.length === 0) {
    uploadStatus.innerText = 'Please select PDF files first.';
    return;
  }

  uploadBtn.disabled = true;
  uploadStatus.innerText = 'Uploading PDFs...';

  const formData = new FormData();
  for (let i = 0; i < files.length; i++) {
    formData.append('files', files[i]);
  }

  try {
    const response = await fetch(`${API_BASE}/upload-pdf`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      throw new Error(`Upload failed: ${response.status}`);
    }

    const data = await response.json();
    uploadStatus.innerText = data.message || 'PDFs uploaded successfully.';
    pdfUploaded = true;
    questionInput.disabled = false;
    sendBtn.disabled = false;

    const pdfNames = data.uploaded_pdfs || files.map(f => f.name);
    renderUploadedPdfs(pdfNames);
    setAutomationInputsEnabled(true);
    appendMessage(`${files.length} PDF(s) uploaded successfully: ${pdfNames.join(', ')}`, 'bot');
  } catch (error) {
    uploadStatus.innerText = 'Upload failed. Make sure the backend is running.';
    console.error(error);
  } finally {
    uploadBtn.disabled = false;
  }
}

async function sendQuestion() {
  // Ask the backend to answer the user's question using the uploaded PDFs.
  const question = questionInput.value.trim();
  if (!question) return;

  appendMessage(question, 'user');
  questionInput.value = '';
  questionInput.disabled = true;
  sendBtn.disabled = true;

  showTypingIndicator();

  const useAgent = agentToggle && agentToggle.checked;
  const endpoint = useAgent ? '/agent' : '/chat';

  try {
    const response = await fetch(`${API_BASE}${endpoint}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ question }),
    });

    if (!response.ok) {
      throw new Error(`Chat request failed: ${response.status}`);
    }

    const data = await response.json();
    hideTypingIndicator();
    const botText = data.answer || data.error || 'No answer returned.';
    appendMessage(botText, 'bot');

    if (data.error) {
      return;
    }

    if (useAgent && data.steps && data.steps.length > 0) {
      appendAgentSteps(data.steps, true, {
        title: 'Agent reasoning steps:',
        historyRole: 'agent-steps',
      });
    }

    if (data.sources && data.sources.length > 0) {
      appendSource(data.sources);
    }
  } catch (error) {
    hideTypingIndicator();
    appendMessage('Error sending question. Check backend and try again.', 'bot');
    console.error(error);
  } finally {
    if (pdfUploaded) {
      questionInput.disabled = false;
      sendBtn.disabled = false;
    }
  }
}

function clearChat() {
  // Clear the chat area and history completely.
  chatArea.innerHTML = '<div class="welcome-message"><p>Upload a PDF to start chatting!</p></div>';
  chatHistory = [];
  saveChatHistory();
}

uploadBtn.addEventListener('click', uploadPdf);
workflowBtn.addEventListener('click', runWorkflowSummary);
sendBtn.addEventListener('click', sendQuestion);
clearBtn.addEventListener('click', clearChat);
questionInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    sendQuestion();
  }
});

loadChatHistory();
fetchUploadedPdfs();
