const poemInput = document.getElementById('poemInput');
const styleInput = document.getElementById('styleInput');
const generateBtn = document.getElementById('generateBtn');
// We'll use generateBtn for both text and image generation
const imageInput = document.getElementById('imageInput');
const clearBtn = document.getElementById('clearBtn');
const tabButtons = document.querySelectorAll('.tab-btn');
const tabContents = document.querySelectorAll('.tab-content');
const styleTags = document.querySelectorAll('.style-tag');
const imagePreview = document.getElementById('imagePreview');

const loadingSection = document.getElementById('loadingSection');
const loadingText = document.getElementById('loadingText');
const errorSection = document.getElementById('errorSection');
const errorMessage = document.getElementById('errorMessage');
const analysisSection = document.getElementById('analysisSection');
const controlsSection = document.getElementById('controlsSection');
const outputSection = document.getElementById('outputSection');
const lineageSection = document.getElementById('lineageSection');

const analysisResult = document.getElementById('analysisResult');
const controlsResult = document.getElementById('controlsResult');
const outputResult = document.getElementById('outputResult');
const refinementInfo = document.getElementById('refinementInfo');
const lineageResult = document.getElementById('lineageResult');
const progressSection = document.getElementById('progressSection');
const progressBar = document.getElementById('progressBar');
const progressText = document.getElementById('progressText');
const themeToggle = document.getElementById('themeToggle');
const includeVocalsEl = document.getElementById('includeVocals');
const voiceSelectEl = document.getElementById('voiceSelect');
const preferOnlineVoicesEl = document.getElementById('preferOnlineVoices');
const vocalsControlsEl = document.querySelector('.vocals-controls');
let vocalEchoBoostEl = null;
const pipelineSection = document.getElementById('pipelineSection');
const stepAnalysis = document.getElementById('step-analysis');
const stepOrchestration = document.getElementById('step-orchestration');
const stepGeneration = document.getElementById('step-generation');
const stepRendering = document.getElementById('step-rendering');
const stepFeedback = document.getElementById('step-feedback');
const useDiffusionEl = document.getElementById('useDiffusion');
// Remember last known control signals to display details reliably
let lastControls = null;

// Theme handling
function applyTheme(theme) {
    const root = document.documentElement; // <html>
    const isDark = theme === 'dark';
    root.setAttribute('data-theme', theme);
    if (themeToggle) {
        themeToggle.querySelector('.toggle-icon').textContent = isDark ? '☀️' : '🌙';
    }
}

// Add an optional "Echo boost" toggle under vocal controls for stronger vocal ambience
try {
    if (vocalsControlsEl) {
        const label = document.createElement('label');
        label.style.display = 'flex';
        label.style.alignItems = 'center';
        label.style.gap = '8px';
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.id = 'vocalEchoBoost';
        label.appendChild(cb);
        const span = document.createElement('span');
        span.textContent = 'Echo boost';
        label.appendChild(span);
        vocalsControlsEl.appendChild(label);
        vocalEchoBoostEl = cb;
    }
} catch (_) {}

// Online/Offline voices persistence
if (preferOnlineVoicesEl) {
    const savedOnlinePref = localStorage.getItem('preferOnlineVoices');
    if (savedOnlinePref !== null) {
        preferOnlineVoicesEl.checked = savedOnlinePref === 'true';
    }
    preferOnlineVoicesEl.addEventListener('change', () => {
        localStorage.setItem('preferOnlineVoices', preferOnlineVoicesEl.checked);
    });
}

// Lightweight toast for UI feedback
function showToast(message) {
    try {
        const t = document.createElement('div');
        t.textContent = message;
        t.style.position = 'fixed';
        t.style.bottom = '20px';
        t.style.right = '20px';
        t.style.padding = '10px 14px';
        t.style.borderRadius = '8px';
        t.style.zIndex = '9999';
        t.style.fontWeight = '600';
        const isDark = (document.documentElement.getAttribute('data-theme') === 'dark');
        t.style.background = isDark ? 'rgba(17,24,39,0.9)' : 'rgba(255,255,255,0.95)';
        t.style.color = isDark ? '#e5e7eb' : '#111827';
        t.style.border = isDark ? '1px solid rgba(255,255,255,0.15)' : '1px solid rgba(0,0,0,0.1)';
        t.style.boxShadow = '0 8px 20px rgba(0,0,0,0.2)';
        document.body.appendChild(t);
        setTimeout(() => { try { t.remove(); } catch(_){} }, 1800);
    } catch (_) {}
}

// Fetch helper with timeout to avoid endless spinner
async function fetchWithTimeout(resource, options = {}) {
    const { timeout = 300000 } = options; // Allow up to 5 minutes for long generations
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeout);
    try {
        const response = await fetch(resource, { ...options, signal: controller.signal });
        clearTimeout(id);
        return response;
    } catch (e) {
        clearTimeout(id);
        if (e.name === 'AbortError') {
            throw new Error('Request timed out. The server is taking too long to respond.');
        }
        throw e;
    }
}

const savedTheme = localStorage.getItem('theme') || (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
applyTheme(savedTheme);
if (themeToggle) {
    themeToggle.addEventListener('click', () => {
        const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
        const next = current === 'dark' ? 'light' : 'dark';
        localStorage.setItem('theme', next);
        applyTheme(next);
        showToast(next === 'dark' ? 'Dark mode enabled' : 'Light mode enabled');
    });
}

// Diffusion toggle persistence
if (useDiffusionEl) {
    const savedDiffusionPref = localStorage.getItem('useDiffusion');
    if (savedDiffusionPref) {
        useDiffusionEl.checked = savedDiffusionPref === 'true';
    }
    useDiffusionEl.addEventListener('change', () => {
        localStorage.setItem('useDiffusion', useDiffusionEl.checked);
    });
}

// Follow OS theme if user hasn't set a preference
try {
    if (!localStorage.getItem('theme') && window.matchMedia) {
        const mq = window.matchMedia('(prefers-color-scheme: dark)');
        const handler = (e) => {
            applyTheme(e.matches ? 'dark' : 'light');
        };
        if (typeof mq.addEventListener === 'function') {
            mq.addEventListener('change', handler);
        } else if (typeof mq.addListener === 'function') {
            mq.addListener(handler);
        }
    }
} catch (e) {}

// Tab switching functionality
tabButtons.forEach(button => {
    button.addEventListener('click', () => {
        // Remove active class from all buttons
        tabButtons.forEach(btn => btn.classList.remove('active'));
        // Add active class to clicked button
        button.classList.add('active');
        
        // Hide all tab contents
        tabContents.forEach(content => content.style.display = 'none');
        
        // Show the selected tab content
        const tabId = button.getAttribute('data-tab');
        document.getElementById(`${tabId}Tab`).style.display = 'block';
    });
});

// Style tag selection
styleTags.forEach(tag => {
    tag.addEventListener('click', () => {
        const style = tag.getAttribute('data-style');
        styleInput.value = style;
        
        // Toggle active class
        styleTags.forEach(t => t.classList.remove('active'));
        tag.classList.add('active');
    });
});

// Image preview
imageInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
        const file = e.target.files[0];
        const reader = new FileReader();
        
        reader.onload = (e) => {
            imagePreview.innerHTML = `<img src="${e.target.result}" alt="Uploaded image">`;
        };
        
        reader.readAsDataURL(file);
    }
});

// Clear button functionality
clearBtn.addEventListener('click', () => {
    poemInput.value = '';
    styleInput.value = '';
    imageInput.value = '';
    imagePreview.innerHTML = '';
    styleTags.forEach(tag => tag.classList.remove('active'));
    hideResults();
});

generateBtn.addEventListener('click', generateSong);

async function generateSong() {
    const activeTab = document.querySelector('.tab-btn.active').getAttribute('data-tab');
    
    const poem = poemInput.value.trim();
    const image = imageInput.files[0];
    const style = styleInput.value.trim();
    const include_vocals = includeVocalsEl ? includeVocalsEl.checked : true;
    const voice_id = voiceSelectEl ? voiceSelectEl.value : undefined;
    const use_diffusion = useDiffusionEl ? useDiffusionEl.checked : false;
    const prefer_offline = preferOnlineVoicesEl ? !preferOnlineVoicesEl.checked : false;
    const vocal_echo_boost = vocalEchoBoostEl ? vocalEchoBoostEl.checked : false;

    if (activeTab === 'text' && !poem) {
        showError('Please enter a poem first!');
        return;
    }

    if (activeTab === 'image' && !image) {
        showError('Please select an image first!');
        return;
    }

    const loadingMessage = activeTab === 'text' ? 'Generating your song...' : 'Generating from image...';
    showLoading(loadingMessage);
    showPipeline();
    resetPipeline();
    setStepActive(stepAnalysis);
    
    const progressMessages = {
        text: ['Analyzing poem...', 'Creating control signals...', 'Generating music...', 'Finalizing audio...'],
        image: ['Extracting text using OCR...', 'Analyzing poem...', 'Generating music...', 'Finalizing audio...']
    };
    const messages = progressMessages[activeTab];
    showProgress(messages[0]);

    let p = 0;
    const timer = setInterval(() => {
        p = Math.min(98, p + Math.random() * 8);
        if (p < 25) updateProgress(p, messages[0]);
        else if (p < 55) updateProgress(p, messages[1]);
        else if (p < 75) updateProgress(p, messages[2]);
        else updateProgress(p, messages[3]);
    }, 500);

    // Set a timeout for the request
    const safetyTimeout = setTimeout(() => {
        try { showError('Operation took too long. Please try again.'); } catch(e) {}
        try { hideLoading(); } catch(e) {}
        try { hideProgress(); } catch(e) {}
        try { clearInterval(timer); } catch(e) {}
    }, 300000); // 5 minutes, to be safe for long vocal synthesis

    hideResults();

    const formData = new FormData();
    formData.append('style', style);
    formData.append('include_vocals', include_vocals ? '1' : '0');
    if (voice_id) formData.append('voice_id', voice_id);
    formData.append('use_diffusion', use_diffusion ? '1' : '0');
    formData.append('vocal_echo_boost', vocal_echo_boost ? '1' : '0');
    formData.append('prefer_offline', prefer_offline ? '1' : '0');

    let endpoint = '';
    if (activeTab === 'text') {
        formData.append('poem', poem);
        endpoint = '/api/generate_song_from_text';
    } else {
        formData.append('image', image);
        endpoint = '/api/generate_song_from_image';
    }

    try {
        setStepDone(stepAnalysis);
        setStepActive(stepOrchestration);
        
        const response = await fetchWithTimeout(endpoint, {
            method: 'POST',
            body: formData,
            timeout: 300000 // 5 minutes
        });

        if (!response.ok) {
            let msg = 'Server error';
            try { msg = (await response.json()).error || msg; } catch (e) { try { msg = await response.text(); } catch(_){} }
            throw new Error(msg || ('HTTP '+response.status));
        }
        
        const data = await response.json();
        setStepDone(stepOrchestration);
        setStepActive(stepGeneration);

        if (data.error) {
            showError(data.error || 'Unknown error occurred.');
        } else {
            if (data.analysis) displayAnalysis(data.analysis);
            if (data.control_signals) displayControls(data.control_signals);
            if (data.output) {
                setStepDone(stepGeneration);
                setStepActive(stepRendering);
                displayOutput(data.output, data.refinement_report);
                setStepDone(stepRendering);
            }
            if (data.lineage) {
                setStepActive(stepFeedback);
                displayLineage(data.lineage);
                setStepDone(stepFeedback);
            }
        }
    } catch (error) {
        if (error && (error.name === 'AbortError' || (''+error).includes('AbortError'))) {
            showError('Request timed out. Please try again.');
        } else {
            showError('Error generating song: ' + (error && error.message ? error.message : error));
        }
    } finally {
        clearInterval(timer);
        clearTimeout(safetyTimeout);
        updateProgress(100, 'Done');
        setTimeout(hideProgress, 400);
        hideLoading();
    }
}


function displayAnalysis(analysis) {
    let html = `<h3>Emotion Detection Results</h3>
        <p><strong>Dominant Emotion:</strong> ${analysis.emotion || 'Unknown'}</p>`;
    
    if (analysis.confidence) {
        html += `<p><strong>Confidence:</strong> ${typeof analysis.confidence === 'number' ? (analysis.confidence * 100).toFixed(1) + '%' : analysis.confidence}</p>`;
    }
    
    if (analysis.word_count) {
        html += `<p><strong>Word Count:</strong> ${analysis.word_count}</p>`;
    }
    
    if (analysis.unique_words) {
        html += `<p><strong>Unique Words:</strong> ${analysis.unique_words}</p>`;
    }
    
    if (analysis.detected_themes) {
        html += `<p><strong>Detected Themes:</strong> ${Array.isArray(analysis.detected_themes) ? analysis.detected_themes.join(', ') : analysis.detected_themes}</p>`;
    }
    
    if (analysis.summary) {
        html += `<p><strong>Summary:</strong> ${analysis.summary}</p>`;
    }
    // If the backend provided the poem text (e.g., from OCR), keep it in the main input
    try {
        if (analysis.poem && poemInput && !poemInput.value.trim()) {
            poemInput.value = analysis.poem;
        }
    } catch (_) {}

    analysisResult.innerHTML = html;
    analysisSection.style.display = 'block';
}

function displayControls(controls) {
    let html = `<h3>Musical Control Parameters</h3>`;
    
    if (controls.emotion) {
        html += `<p><strong>Emotion Tag:</strong> ${controls.emotion}</p>`;
    }
    
    if (controls.tempo || controls.tempo_bpm) {
        html += `<p><strong>Tempo:</strong> ${controls.tempo_bpm || controls.tempo}${controls.tempo_marking ? ' (' + controls.tempo_marking + ')' : ''}</p>`;
    }
    
    if (controls.key) {
        html += `<p><strong>Key:</strong> ${controls.key}</p>`;
    }
    
    if (controls.mode) {
        html += `<p><strong>Mode:</strong> ${controls.mode}</p>`;
    }
    
    if (controls.genre) {
        html += `<p><strong>Genre:</strong> ${controls.genre}</p>`;
    }
    
    if (controls.primary_instrument) {
        html += `<p><strong>Primary Instrument:</strong> ${controls.primary_instrument}</p>`;
    }
    
    if (controls.instrumentation) {
        html += `<p><strong>Full Instrumentation:</strong> ${Array.isArray(controls.instrumentation) ? controls.instrumentation.join(', ') : controls.instrumentation}</p>`;
    }
    
    if (controls.dynamics) {
        html += `<p><strong>Dynamics:</strong> ${controls.dynamics}</p>`;
    }
    
    if (controls.structure) {
        if (typeof controls.structure === 'object') {
            html += `<p><strong>Structure:</strong> ${controls.structure.form} (${controls.structure.estimated_duration})</p>`;
        } else {
            html += `<p><strong>Structure:</strong> ${controls.structure}</p>`;
        }
    }
    
    controlsResult.innerHTML = html;
    controlsSection.style.display = 'block';
    // cache last controls for output fallback
    try { lastControls = controls || lastControls; } catch(_) {}
}

function displayOutput(output, refinement) {
    const generationInfo = document.getElementById('generationInfo');
    if (generationInfo) {
        if (output.metadata && output.metadata.generation_type) {
            if (output.metadata.generation_type === 'diffusion') {
                generationInfo.className = 'generation-info diffusion';
                generationInfo.textContent = 'Diffusion Used';
            } else {
                generationInfo.className = 'generation-info fallback';
                generationInfo.textContent = 'Fast Fallback Used';
            }
            generationInfo.style.display = 'inline-block';
        } else {
            generationInfo.style.display = 'none';
        }
    }

    let html = `
        <h3>${output.title || 'Generated Song'}</h3>
        <p><strong>Status:</strong> Successfully Generated</p>`;
        
    // Check if we have an audio file to display
    if (output.audio_file || output.audio_path) {
        const audioSrc = output.audio_file ? `/static/audio/${output.audio_file}` : output.audio_path;
        if (audioSrc) {
            html += `
            <audio controls src="${audioSrc}" style="width: 100%; margin-top: 15px;">
                Your browser does not support the audio element.
            </audio>`;
            // Add MP3 download button
            const dlHref = audioSrc;
            html += `
            <div style="margin-top: 12px;">
              <a href="${dlHref}" download class="btn btn-primary" style="display:inline-block; text-decoration:none;">
                Download MP3
              </a>
            </div>`;
        } else {
            html += `<p><em>Audio generation not available. Song metadata created successfully.</em></p>`;
        }
    } else {
        html += `<p><em>Audio generation not available. Song metadata created successfully.</em></p>`;
    }
    
    // Resolve details with robust fallbacks: metadata -> complete_metadata -> lastControls
    const mp = output && output.complete_metadata && output.complete_metadata.musical_properties ? output.complete_metadata.musical_properties : null;
    const md = output && output.metadata ? output.metadata : null;
    const lc = lastControls || {};
    const emotion = (md && md.emotion) || (output && output.complete_metadata && output.complete_metadata.emotion) || lc.emotion || 'Unknown';
    const genre = (md && md.genre) || (mp && mp.genre) || lc.genre || 'Unknown';
    const keySig = (md && md.key) || (mp && mp.key) || lc.key || 'Unknown';
    const tempoStr = (md && (md.tempo_bpm || md.tempo)) ? (md.tempo_bpm || md.tempo) : (mp && mp.tempo_bpm ? (mp.tempo_bpm + ' BPM' + (mp.tempo_marking ? ' ('+mp.tempo_marking+')' : '')) : (lc.tempo_bpm ? (lc.tempo_bpm + ' BPM' + (lc.tempo_marking ? ' ('+lc.tempo_marking+')' : '')) : 'Unknown'));
    const instr = (md && md.instrumentation) || (mp && mp.instrumentation) || lc.instrumentation || 'Unknown';
    const instrStr = Array.isArray(instr) ? instr.join(', ') : instr;

    // Try to surface lyric alignment information, if present
    let alignmentHtml = '';
    try {
        const gi = output && output.complete_metadata && output.complete_metadata.generation_info ? output.complete_metadata.generation_info : null;
        const align = gi && gi.lyric_alignment && Array.isArray(gi.lyric_alignment) ? gi.lyric_alignment : null;
        if (align && align.length > 0) {
            const previewItems = align.slice(0, 5).map(l => {
                const line = (l.line || '').toString();
                const st = (l.start || l.start_ms || 0);
                const en = (l.end || l.end_ms || 0);
                const stStr = typeof st === 'number' ? st.toFixed ? st.toFixed(2) : st : st;
                const enStr = typeof en === 'number' ? en.toFixed ? en.toFixed(2) : en : en;
                return `<li><strong>${stStr}</strong>s – <strong>${enStr}</strong>s: ${line}</li>`;
            }).join('');
            alignmentHtml = `
        <div class="info-card" style="margin-top: 16px; padding: 15px; border-radius: 8px;">
          <h4>Lyrics Alignment</h4>
          <p style="margin:6px 0 8px;">The AI aligned your poem lines to the vocals. First few timings:</p>
          <ul style="margin-left: 20px;">
            ${previewItems}
          </ul>
        </div>`;
        }
    } catch (e) {
        // If anything goes wrong here, just skip alignment display
    }

    html += `<div class="info-card" style="margin-top: 20px; padding: 15px; border-radius: 8px;">
             <h4>Composition Details:</h4>
             <p><strong>Emotion:</strong> ${emotion}</p>
            <p><strong>Genre:</strong> ${genre}</p>
            <p><strong>Key:</strong> ${keySig}</p>
            <p><strong>Tempo:</strong> ${tempoStr}</p>
            <p><strong>Instrumentation:</strong> ${instrStr}</p>
        </div>
        ${alignmentHtml}
        <div class="info-card" style="margin-top: 16px; padding: 15px; border-radius: 8px;">
          <h4>Improve the result</h4>
          <p style="margin:6px 0 8px;">Tell the AI how to refine it (e.g., faster, softer, more instruments, raga yaman, more tabla, louder vocals).</p>
          <textarea id="feedbackInput" rows="3"></textarea>
          <div style="margin-top:10px; display:flex; gap:12px; flex-wrap:wrap;">
            <button id="refineBtn" class="btn btn-secondary" type="button">Improve</button>
          </div>
        </div>
    `;
    
    if (refinement && refinement.refinement_applied) {
        refinementInfo.innerHTML = `
            <h4>Refinement Applied</h4>
            <p><strong>Total Iterations:</strong> ${refinement.total_iterations}</p>
            <p><strong>Improvements Made:</strong></p>
            <ul style="margin-left: 20px;">
                ${refinement.improvements.map(imp => 
                    `<li>${imp.parameter}: ${imp.from} → ${imp.to}</li>`
                ).join('')}
            </ul>
        `;
        refinementInfo.style.display = 'block';
    } else {
        refinementInfo.style.display = 'none';
    }
    // Inject the built HTML into the output area so the audio player is shown
    outputResult.innerHTML = html;
    outputSection.style.display = 'block';

    // Wire refine button
    const refineBtn = document.getElementById('refineBtn');
    if (refineBtn) {
        refineBtn.addEventListener('click', refineWithFeedback);
    }
}

function displayLineage(lineage) {
    if (!lineageResult || !lineageSection) {
        return; // lineage UI removed; skip safely
    }
    const lineageData = {
        generation_id: lineage.id,
        emotion: lineage.emotion,
        tempo: lineage.tempo,
        key: lineage.musical_key,
        instrumentation: lineage.instrumentation,
        genre: lineage.genre,
        refinement_applied: lineage.refinement_applied === 1,
        refinement_iterations: lineage.refinement_iterations,
        final_alignment_score: lineage.final_alignment_score,
        created_at: new Date(lineage.created_at * 1000).toLocaleString(),
        completed_at: new Date(lineage.completed_at * 1000).toLocaleString()
    };
    
    lineageResult.innerHTML = `<pre>${JSON.stringify(lineageData, null, 2)}</pre>`;
    lineageSection.style.display = 'block';
}

function showLoading(message) {
    loadingText.textContent = message;
    loadingSection.style.display = 'block';
    generateBtn.disabled = true;
    hideError();
}

function hideLoading() {
    loadingSection.style.display = 'none';
    generateBtn.disabled = false;
}

function hideResults() {
    if (analysisSection) analysisSection.style.display = 'none';
    if (controlsSection) controlsSection.style.display = 'none';
    if (outputSection) outputSection.style.display = 'none';
    if (lineageSection) lineageSection.style.display = 'none';
    hideError();
}

// Pipeline helpers
function resetPipeline() {
    if (!pipelineSection) return;
    [stepAnalysis, stepOrchestration, stepGeneration, stepRendering, stepFeedback].forEach(s => {
        if (!s) return;
        s.classList.remove('active');
        s.classList.remove('done');
    });
}

function showPipeline() {
    if (pipelineSection) pipelineSection.style.display = 'block';
}

function setStepActive(el) {
    if (!el) return;
    el.classList.add('active');
}

function setStepDone(el) {
    if (!el) return;
    el.classList.remove('active');
    el.classList.add('done');
}

function showError(message) {
    errorMessage.textContent = message;
    errorSection.style.display = 'block';
}

function hideError() {
    errorSection.style.display = 'none';
}

// Progress helpers
function showProgress(message) {
    progressBar.style.width = '0%';
    progressText.textContent = message || 'Starting pipeline...';
    progressSection.style.display = 'block';
}

function updateProgress(percent, message) {
    progressBar.style.width = `${Math.min(100, Math.max(0, percent))}%`;
    if (message) progressText.textContent = message;
}

function hideProgress() {
    progressSection.style.display = 'none';
}

// Feedback refinement
async function refineWithFeedback() {
    try {
        const poem = poemInput.value.trim();
        const style = styleInput.value.trim();
        const feedbackEl = document.getElementById('feedbackInput');
        const feedback = feedbackEl ? feedbackEl.value.trim() : '';
        const include_vocals = includeVocalsEl ? includeVocalsEl.checked : true;
        const voice_id = voiceSelectEl ? voiceSelectEl.value : undefined;
        const use_diffusion = useDiffusionEl ? useDiffusionEl.checked : false;
        const prefer_offline = preferOnlineVoicesEl ? !preferOnlineVoicesEl.checked : false;
        const vocal_echo_boost = vocalEchoBoostEl ? vocalEchoBoostEl.checked : false;

        if (!poem) {
            showError('Please enter a poem first!');
            return;
        }

        showLoading('Refining with your feedback...');
        showPipeline();
        resetPipeline();
        setStepActive(stepAnalysis);
        showProgress('Analyzing + applying feedback...');

        // progress ticker and safety timeout
        let p = 0;
        const timer = setInterval(() => {
            p = Math.min(98, p + Math.random() * 8);
            if (p < 40) updateProgress(p, 'Analyzing + applying feedback...');
            else if (p < 70) updateProgress(p, 'Generating music...');
            else updateProgress(p, 'Finalizing audio...');
        }, 500);
        const safetyTimer = setTimeout(() => {
            try { showError('Operation took too long. Please try again.'); } catch(e) {}
            try { hideLoading(); } catch(e) {}
            try { hideProgress(); } catch(e) {}
            try { clearInterval(timer); } catch(e) {}
        }, 125000);

        setStepDone(stepAnalysis);
        setStepActive(stepOrchestration);
        const resp = await fetchWithTimeout('/api/refine', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ poem, style, feedback, include_vocals, voice_id, use_diffusion, prefer_offline, vocal_echo_boost }),
            timeout: 120000
        });
        if (!resp.ok) {
            let msg = 'Server error';
            try { msg = (await resp.json()).error || msg; } catch (e) { try { msg = await resp.text(); } catch(_){} }
            throw new Error(msg || ('HTTP '+resp.status));
        }
        const data = await resp.json();
        if (data.error) {
            showError(data.error || 'Refinement failed');
            return;
        }
        // Render refined results
        if (data.analysis) displayAnalysis(data.analysis);
        if (data.control_signals) displayControls(data.control_signals);
        if (data.output) {
            setStepDone(stepOrchestration);
            setStepActive(stepGeneration);
            setStepDone(stepGeneration);
            setStepActive(stepRendering);
            displayOutput(data.output, data.refinement_report || null);
            setStepDone(stepRendering);
        }
        setStepActive(stepFeedback);
        setStepDone(stepFeedback);
    } catch (e) {
        if (e && (e.name === 'AbortError' || (''+e).includes('AbortError'))) {
            showError('Request timed out. Please try again.');
        } else {
            showError('Error refining: ' + (e && e.message ? e.message : e));
        }
    } finally {
        try { updateProgress(100, 'Done'); } catch(_) {}
        try { setTimeout(hideProgress, 400); } catch(_) {}
        try { hideLoading(); } catch(_) {}
        try { clearInterval(timer); } catch(_) {}
        try { clearTimeout(safetyTimer); } catch(_) {}
    }
}
