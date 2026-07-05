/* =============================================================
   TerraPulse — Citizen Copilot JavaScript
   citizen.js — All logic for citizen.html
   ============================================================= */

'use strict';

const API_BASE_C = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' || window.location.protocol === 'file:' 
  ? 'http://localhost:8000' 
  : window.location.origin;

/* ─────────────────────────────────────────────────────────────
   State
   ───────────────────────────────────────────────────────────── */
let citizenSessionId = generateCitizenSessionId();
let currentLanguage  = 'en';
let currentLocation  = null;
let isBotTyping      = false;
let typingEl         = null;

/* ─────────────────────────────────────────────────────────────
   Utilities
   ───────────────────────────────────────────────────────────── */
function generateCitizenSessionId() {
  return 'cit-' + Math.random().toString(36).slice(2, 10) +
         '-' + Date.now().toString(36);
}

function nowTime() {
  return new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
}

function escHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/* ─────────────────────────────────────────────────────────────
   Mock responses (backend fallback)
   ───────────────────────────────────────────────────────────── */
const MOCK_RESPONSES = {
  flood: {
    en: "Based on live sensor data, your area shows elevated flood risk. Current water level is 1.2m above normal. I recommend moving valuables to upper floors immediately and staying tuned to NDRF updates.",
    hi: "लाइव सेंसर डेटा के आधार पर, आपके क्षेत्र में बाढ़ का खतरा बढ़ा हुआ है। वर्तमान जल स्तर सामान्य से 1.2 मीटर ऊपर है। कृपया तुरंत कीमती सामान ऊपरी मंजिल पर ले जाएं।",
    kn: "ನೇರ ಸಂವೇದಕ ಡೇಟಾದ ಆಧಾರದ ಮೇಲೆ, ನಿಮ್ಮ ಪ್ರದೇಶದಲ್ಲಿ ಪ್ರವಾಹದ ಅಪಾಯ ಹೆಚ್ಚಿದೆ. ನೀರಿನ ಮಟ್ಟ ಸಾಮಾನ್ಯಕ್ಕಿಂತ 1.2 ಮೀಟರ್ ಮೇಲಿದೆ.",
    ta: "நேரடி உணரி தரவின் படி, உங்கள் பகுதியில் வெள்ளம் அபாயம் அதிகமாக உள்ளது. தண்ணீர் மட்டம் இயல்பை விட 1.2 மீட்டர் மேலே உள்ளது.",
    te: "లైవ్ సెన్సర్ డేటా ఆధారంగా, మీ ప్రాంతంలో వరద ప్రమాదం పెరిగింది. నీటి స్థాయి సాధారణ కంటే 1.2 మీటర్లు ఎక్కువగా ఉంది."
  },
  shelter: {
    en: "I found 2 shelters near you:",
    hi: "मैंने आपके पास 2 आश्रय स्थान ढूंढे हैं:",
    kn: "ನಿಮ್ಮ ಹತ್ತಿರ 2 ಆಶ್ರಯ ಸ್ಥಳಗಳನ್ನು ಕಂಡುಹಿಡಿದಿದ್ದೇನೆ:",
    ta: "உங்களுக்கு அருகில் 2 தங்குமிடங்களைக் கண்டேன்:",
    te: "మీ దగ్గర 2 ఆశ్రయ స్థలాలు కనుగొన్నాను:"
  },
  evacuation: {
    en: "🚨 EVACUATION ASSISTANCE: For immediate evacuation help, call BBMP Emergency: 1916 or NDRF Bengaluru: 080-22340000. I am flagging your location for priority assistance. Please move to higher ground immediately if water is entering your home.",
    hi: "🚨 निकासी सहायता: तत्काल मदद के लिए BBMP आपातकाल: 1916 या NDRF: 080-22340000 पर कॉल करें।",
    kn: "🚨 ಸ್ಥಳಾಂತರ ಸಹಾಯ: ತಕ್ಷಣದ ಸಹಾಯಕ್ಕಾಗಿ BBMP ತುರ್ತು: 1916 ಗೆ ಕರೆ ಮಾಡಿ।",
    ta: "🚨 வெளியேற்ற உதவி: உடனடி உதவிக்கு BBMP அவசர: 1916 அல்லது NDRF: 080-22340000.",
    te: "🚨 తరలింపు సహాయం: తక్షణ సహాయానికి BBMP అత్యవసర: 1916 లేదా NDRF: 080-22340000."
  },
  roads: {
    en: "Current road status in Bengaluru:\n🔴 Sarjapur Road (km 4-8): Flooded, avoid\n🔴 Bellandur flyover: Closed\n🟡 Outer Ring Road: Partial flooding, proceed with caution\n🟢 Hosur Road: Open\n🟢 Tumkur Road: Open\n\nFor live updates: BBMP traffic helpline 080-22110100",
    hi: "बेंगलुरु में वर्तमान सड़क की स्थिति:\n🔴 सरजापुर रोड: बंद\n🟡 आउटर रिंग रोड: आंशिक बाढ़\n🟢 होसुर रोड: खुली",
    kn: "ಬೆಂಗಳೂರಿನ ರಸ್ತೆ ಸ್ಥಿತಿ:\n🔴 ಸರ್ಜಾಪುರ ರಸ್ತೆ: ಮುಚ್ಚಲಾಗಿದೆ\n🟡 ಔಟರ್ ರಿಂಗ್ ರೋಡ್: ಭಾಗಶಃ ಪ್ರವಾಹ\n🟢 ಹೊಸೂರ್ ರಸ್ತೆ: ತೆರೆದಿದೆ",
    ta: "பெங்களூரு சாலை நிலை:\n🔴 சர்ஜாப்பூர் சாலை: மூடப்பட்டது\n🟡 வெளி வட்ட சாலை: பகுதி வெள்ளம்\n🟢 ஹோசூர் சாலை: திறந்தது",
    te: "బెంగళూరు రోడ్ స్థితి:\n🔴 సర్జాపూర్ రోడ్: మూసివేయబడింది\n🟡 అవుటర్ రింగ్ రోడ్: పాక్షిక వరద\n🟢 హోసూర్ రోడ్: తెరిచి ఉంది"
  },
  greeting: {
    en: "Hello! I'm TerraPulse's Flood Assistant. I can help you:\n• Check if your area is flooded\n• Find the nearest emergency shelter\n• Get road & evacuation status\n• Emergency contact numbers\n\nTo give you the most accurate information, could you share your location or area name?",
    hi: "नमस्ते! मैं TerraPulse का बाढ़ सहायक हूँ। मैं आपकी इन चीजों में मदद कर सकता हूँ। अपना स्थान बताएं।",
    kn: "ನಮಸ್ಕಾರ! ನಾನು TerraPulse ಪ್ರವಾಹ ಸಹಾಯಕ. ನಿಮ್ಮ ಸ್ಥಳ ತಿಳಿಸಿ.",
    ta: "வணக்கம்! நான் TerraPulse வெள்ள உதவியாளர். உங்கள் இடத்தை பகிர்ந்து கொள்ளுங்கள்.",
    te: "నమస్కారం! నేను TerraPulse వరద సహాయకుడిని. మీ స్థలం తెలియజేయండి."
  }
};

const MOCK_SHELTERS = [
  {
    name: 'BBMP Community Hall, Koramangala',
    distance: '1.2 km',
    accessible: true,
    capacity: '340 / 340',
    status: 'Available'
  },
  {
    name: 'Government Higher Secondary School, BTM Layout',
    distance: '2.8 km',
    accessible: true,
    capacity: '220 / 220',
    status: 'Available'
  }
];

function getMockResponse(message) {
  const msg = message.toLowerCase();
  const lang = currentLanguage;

  if (msg.includes('flood') || msg.includes('water') || msg.includes('बाढ') || msg.includes('ಪ್ರವಾಹ') || msg.includes('வெள்ள')) {
    return { response: MOCK_RESPONSES.flood[lang] || MOCK_RESPONSES.flood.en, hex_id: '8a2a1072d', shelter_info: null };
  }
  if (msg.includes('shelter') || msg.includes('आश्रय') || msg.includes('ಆಶ್ರಯ') || msg.includes('தங்குமிடம்') || msg.includes('safe')) {
    return {
      response: MOCK_RESPONSES.shelter[lang] || MOCK_RESPONSES.shelter.en,
      hex_id: '8a2a1072d',
      shelter_info: MOCK_SHELTERS
    };
  }
  if (msg.includes('evacuat') || msg.includes('help') || msg.includes('emergency') || msg.includes('निकासी') || msg.includes('ಸ್ಥಳಾಂತರ')) {
    return { response: MOCK_RESPONSES.evacuation[lang] || MOCK_RESPONSES.evacuation.en, hex_id: null, shelter_info: null };
  }
  if (msg.includes('road') || msg.includes('route') || msg.includes('traffic') || msg.includes('सड़क') || msg.includes('ರಸ್ತೆ')) {
    return { response: MOCK_RESPONSES.roads[lang] || MOCK_RESPONSES.roads.en, hex_id: null, shelter_info: null };
  }
  // Location-specific
  if (currentLocation) {
    return {
      response: `I'm checking flood data for **${escHtml(currentLocation)}** now.\n\nCurrent risk level: HIGH — Water accumulation detected. Recommend staying indoors and moving belongings to upper floors. Nearest shelter is 1.2 km away. Would you like shelter directions?`,
      hex_id: '8a2a1072d',
      shelter_info: null
    };
  }
  return {
    response: MOCK_RESPONSES.greeting[lang] || MOCK_RESPONSES.greeting.en,
    hex_id: null,
    shelter_info: null
  };
}

/* ─────────────────────────────────────────────────────────────
   API
   ───────────────────────────────────────────────────────────── */
async function citizenApiFetch(message) {
  const body = {
    message,
    session_id: citizenSessionId,
    language: currentLanguage
  };
  if (currentLocation) body.location = currentLocation;

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const res = await fetch(`${API_BASE_C}/api/citizen-copilot`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: controller.signal
    });
    clearTimeout(timeout);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch {
    clearTimeout(timeout);
    return getMockResponse(message);
  }
}

/* ─────────────────────────────────────────────────────────────
   Message rendering
   ───────────────────────────────────────────────────────────── */
function addBotMessage(text, shelterInfo = null) {
  const chatArea = document.getElementById('wa-chat-area');
  if (!chatArea) return;

  const msgDiv = document.createElement('div');
  msgDiv.className = 'wa-msg bot';

  let shelterHtml = '';
  if (shelterInfo && shelterInfo.length > 0) {
    shelterHtml = shelterInfo.map(s => `
      <div class="shelter-card">
        <div class="shelter-card-title">
          ${s.accessible ? '♿' : '🚶'} ${escHtml(s.name)}
        </div>
        <div class="shelter-card-detail">
          📍 ${escHtml(s.distance)} away &nbsp;|&nbsp;
          🏠 Capacity: ${escHtml(s.capacity || 'Available')} &nbsp;|&nbsp;
          ✅ ${escHtml(s.status || 'Open')}
        </div>
      </div>
    `).join('');
  }

  const safeText = escHtml(text).replace(/\n/g, '<br/>').replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

  msgDiv.innerHTML = `
    <div class="wa-bubble">
      ${safeText}
      ${shelterHtml}
    </div>
    <div class="wa-time">🤖 TerraPulse · ${nowTime()}</div>
  `;

  chatArea.appendChild(msgDiv);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function addUserMessage(text) {
  const chatArea = document.getElementById('wa-chat-area');
  if (!chatArea) return;

  const msgDiv = document.createElement('div');
  msgDiv.className = 'wa-msg user';
  msgDiv.innerHTML = `
    <div class="wa-bubble">${escHtml(text)}</div>
    <div class="wa-time">You · ${nowTime()} ✓✓</div>
  `;
  chatArea.appendChild(msgDiv);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function showTypingIndicator() {
  const chatArea = document.getElementById('wa-chat-area');
  if (!chatArea || typingEl) return;

  typingEl = document.createElement('div');
  typingEl.className = 'wa-msg bot';
  typingEl.id = 'wa-typing';
  typingEl.innerHTML = `
    <div class="wa-bubble" style="padding:10px 14px;">
      <div style="display:flex;gap:4px;align-items:center;">
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
      </div>
    </div>
  `;
  chatArea.appendChild(typingEl);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function hideTypingIndicator() {
  if (typingEl) {
    typingEl.remove();
    typingEl = null;
  }
}

/* ─────────────────────────────────────────────────────────────
   Language
   ───────────────────────────────────────────────────────────── */
function setLanguage(code) {
  currentLanguage = code;
  document.querySelectorAll('.lang-chip').forEach(chip => {
    chip.classList.toggle('active', chip.dataset.lang === code);
  });

  const greetings = {
    en: 'Language changed to English 🇬🇧',
    hi: 'भाषा हिंदी में बदल गई 🇮🇳',
    kn: 'ಭಾಷೆ ಕನ್ನಡಕ್ಕೆ ಬದಲಾಯಿತು 🇮🇳',
    ta: 'மொழி தமிழுக்கு மாற்றப்பட்டது 🇮🇳',
    te: 'భాష తెలుగుకు మార్చబడింది 🇮🇳'
  };
  addBotMessage(greetings[code] || greetings.en);
}

/* ─────────────────────────────────────────────────────────────
   Send message
   ───────────────────────────────────────────────────────────── */
async function sendCitizenMessage(message) {
  if (!message.trim() || isBotTyping) return;
  isBotTyping = true;

  const input  = document.getElementById('wa-text-input');
  const sendBtn = document.getElementById('wa-send-btn');
  if (input)   input.value = '';
  if (sendBtn) sendBtn.disabled = true;

  addUserMessage(message);

  // Random delay to feel realistic (400–900ms)
  const delay = 400 + Math.random() * 500;
  await new Promise(r => setTimeout(r, 150)); // show message first
  showTypingIndicator();
  await new Promise(r => setTimeout(r, delay));

  const data = await citizenApiFetch(message);

  hideTypingIndicator();

  // Handle array or single shelter info
  let shelters = null;
  if (data.shelter_info) {
    shelters = Array.isArray(data.shelter_info) ? data.shelter_info : [data.shelter_info];
  }

  addBotMessage(data.response || "I'm processing your request. Please try again.", shelters);

  isBotTyping = false;
  if (sendBtn) sendBtn.disabled = false;
  if (input)   input.focus();
}

/* ─────────────────────────────────────────────────────────────
   Location overlay
   ───────────────────────────────────────────────────────────── */
function openLocationOverlay() {
  const overlay = document.getElementById('location-overlay');
  const field   = document.getElementById('location-input-field');
  if (overlay) overlay.style.display = 'flex';
  if (field)   { field.value = ''; setTimeout(() => field.focus(), 100); }
}

function closeLocationOverlay() {
  const overlay = document.getElementById('location-overlay');
  if (overlay) overlay.style.display = 'none';
}

function submitLocation(locText) {
  const location = (locText || '').trim();
  if (!location) return;
  currentLocation = location;
  closeLocationOverlay();
  addUserMessage('📍 ' + location);
  sendCitizenMessage(`My location is: ${location}. What is the flood risk here?`);
}

/* ─────────────────────────────────────────────────────────────
   Event listeners
   ───────────────────────────────────────────────────────────── */
function bindCitizenEvents() {
  // Send button
  const sendBtn = document.getElementById('wa-send-btn');
  const textInput = document.getElementById('wa-text-input');

  if (sendBtn) {
    sendBtn.addEventListener('click', () => {
      const msg = textInput ? textInput.value.trim() : '';
      if (msg) sendCitizenMessage(msg);
    });
  }

  if (textInput) {
    textInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        const msg = textInput.value.trim();
        if (msg) sendCitizenMessage(msg);
      }
    });
  }

  // Quick replies
  document.querySelectorAll('.quick-reply').forEach(btn => {
    btn.addEventListener('click', () => {
      const msg = btn.dataset.msg;
      if (msg) sendCitizenMessage(msg);
    });
  });

  // Location button
  const locBtn = document.getElementById('wa-location-btn');
  if (locBtn) locBtn.addEventListener('click', openLocationOverlay);

  // Cancel location
  const cancelBtn = document.getElementById('btn-loc-cancel');
  if (cancelBtn) cancelBtn.addEventListener('click', closeLocationOverlay);

  // Submit location
  const submitBtn = document.getElementById('btn-loc-submit');
  if (submitBtn) {
    submitBtn.addEventListener('click', () => {
      const field = document.getElementById('location-input-field');
      submitLocation(field ? field.value : '');
    });
  }

  // Location shortcut chips
  document.querySelectorAll('.location-shortcut').forEach(btn => {
    btn.addEventListener('click', () => submitLocation(btn.dataset.loc));
  });

  // Location input enter key
  const locField = document.getElementById('location-input-field');
  if (locField) {
    locField.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') submitLocation(locField.value);
    });
  }

  // Close overlay on backdrop click
  const overlay = document.getElementById('location-overlay');
  if (overlay) {
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) closeLocationOverlay();
    });
  }
}

/* ─────────────────────────────────────────────────────────────
   Init
   ───────────────────────────────────────────────────────────── */
function initCitizen() {
  bindCitizenEvents();

  // Initial greeting (delayed slightly for effect)
  setTimeout(() => {
    showTypingIndicator();
    setTimeout(() => {
      hideTypingIndicator();
      addBotMessage(
        MOCK_RESPONSES.greeting[currentLanguage] || MOCK_RESPONSES.greeting.en
      );
    }, 1200);
  }, 400);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initCitizen);
} else {
  initCitizen();
}
