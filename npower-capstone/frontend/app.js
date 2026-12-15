const $ = (id) => document.getElementById(id);
let data, activeSet, index = 0, selectedDomain = 'all', selectedTopic = 'all', visibleQuestions = [], selected = new Set(), submitted = false, answered = new Map();
let pendingAnswer = null;
const progressKey = 'capstone-quiz-progress-v1';
const answerKey = (q) => `${q.setId}:${q.number}`;
const scopeQuestions = () => activeSet
  ? activeSet.questions.map(q => ({ ...q, setId: activeSet.id }))
  : data.sets.flatMap(set => set.questions.map(q => ({ ...q, setId: set.id })));

function saveProgress(question) {
  try {
    localStorage.setItem(progressKey, JSON.stringify({
      setId: activeSet?.id ?? null,
      domain: selectedDomain,
      topic: selectedTopic,
      question: question ? answerKey(question) : null,
      selected: [...selected],
      answers: [...answered],
    }));
  } catch {
    // Practice still works when browser storage is unavailable or full.
  }
}

function restoreProgress() {
  let progress;
  try {
    progress = JSON.parse(localStorage.getItem(progressKey));
  } catch {
    // An unreadable saved session starts with the default selections.
  }

  if (progress && typeof progress === 'object') {
    activeSet = data.sets.find(set => set.id === progress.setId) ?? null;
    if (data.domains.some(domain => domain.id === progress.domain)) selectedDomain = progress.domain;
    if ((data.topics || []).some(topic => topic.id === progress.topic)) selectedTopic = progress.topic;
  }

  $('setSelect').value = activeSet ? String(activeSet.id) : 'all';
  updateDomainOptions();
  if (!progress || typeof progress !== 'object') return;

  const questions = new Map(data.sets.flatMap(set =>
    set.questions.map(question => [answerKey({ ...question, setId: set.id }), question])));
  const validChoices = (choices, question) => Array.isArray(choices)
    && choices.length > 0
    && choices.every(letter => question.options.some(option => option.letter === letter));

  if (Array.isArray(progress.answers)) {
    for (const entry of progress.answers) {
      if (!Array.isArray(entry)) continue;
      const [key, result] = entry;
      const question = questions.get(key);
      if (question && typeof result?.isCorrect === 'boolean'
        && validChoices(result.selected, question) && validChoices(result.correct, question)) {
        answered.set(key, {
          isCorrect: result.isCorrect,
          selected: result.selected,
          correct: result.correct,
          explanation: typeof result.explanation === 'string' ? result.explanation : '',
        });
      }
    }
  }

  const savedIndex = visibleQuestions.findIndex(question => answerKey(question) === progress.question);
  if (savedIndex >= 0) {
    index = savedIndex;
    if (validChoices(progress.selected, visibleQuestions[index])) selected = new Set(progress.selected);
  }
}

async function init() {
  const response = await fetch('http://127.0.0.1:8083/api/quiz-data');
  if (!response.ok) throw new Error('The quiz data could not be loaded.');
  data = await response.json();
  const select = $('setSelect');
  const domainSelect = $('domainSelect');
  const allSets = document.createElement('option');
  allSets.value = 'all';
  allSets.textContent = `All sets · ${data.sets.reduce((sum, set) => sum + set.count, 0)} questions`;
  select.append(allSets);
  data.sets.forEach((set) => {
    const option = document.createElement('option');
    option.value = set.id;
    option.textContent = `${set.title} · ${set.count} questions`;
    select.append(option);
  });
  const allDomains = document.createElement('option');
  allDomains.value = 'all';
  domainSelect.append(allDomains);
  data.domains.forEach((domain) => {
    const option = document.createElement('option');
    option.value = domain.id;
    domainSelect.append(option);
  });
  select.addEventListener('change', () => { activeSet = select.value === 'all' ? null : data.sets.find(s => s.id === Number(select.value)); index = 0; selected.clear(); updateDomainOptions(); render(); });
  domainSelect.addEventListener('change', () => { selectedDomain = domainSelect.value; index = 0; selected.clear(); updateTopicOptions(); render(); });
  $('topicSelect').addEventListener('change', () => { selectedTopic = $('topicSelect').value; index = 0; selected.clear(); render(); });
  $('submit').addEventListener('click', submitAnswer);
  $('next').addEventListener('click', () => move(1));
  $('previous').addEventListener('click', () => move(-1));
  $('restart').addEventListener('click', () => { const keys = new Set(visibleQuestions.map(answerKey)); for (const key of answered.keys()) if (keys.has(key)) answered.delete(key); selected.clear(); index = 0; render(); });
  activeSet = null;
  restoreProgress();
  render();
}

function updateDomainOptions() {
  const select = $('domainSelect');
  const questions = scopeQuestions();
  const all = questions.length;
  select.options[0].textContent = `All sections · ${all} questions`;
  data.domains.forEach((domain, i) => {
    const count = questions.filter(q => q.domain === domain.id).length;
    select.options[i + 1].textContent = `Section ${i + 1} · ${domain.short} (${domain.weight}) · ${count} questions`;
  });
  select.value = selectedDomain;
  updateTopicOptions();
  updateVisibleQuestions();
}

function updateTopicOptions() {
  const select = $('topicSelect');
  const questions = QuizLogic.filterQuestions(scopeQuestions(), selectedDomain);
  select.replaceChildren();
  const addOption = (value, label, parent = select) => {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = label;
    parent.append(option);
  };
  addOption('all', `All topics · ${questions.length} questions`);
  const groups = new Map();
  (data.topics || []).forEach(topic => {
    const groupName = topic.group === 'Service groups' ? 'Service groups' : (topic.name.split(' · ')[0] || 'Focused topics');
    if (!groups.has(groupName)) {
      const group = document.createElement('optgroup');
      group.label = groupName;
      groups.set(groupName, group);
      select.append(group);
    }
    const count = QuizLogic.filterQuestions(questions, 'all', topic.id).length;
    addOption(topic.id, `${topic.name} · ${count} questions`, groups.get(groupName));
  });
  select.value = selectedTopic;
}

function updateVisibleQuestions() {
  visibleQuestions = QuizLogic.filterQuestions(scopeQuestions(), selectedDomain, selectedTopic);
}

function move(delta) {
  const current = QuizLogic.currentQuestion(visibleQuestions, index);
  if (delta > 0 && !QuizLogic.canMoveNext(current && answered.has(answerKey(current)), index === visibleQuestions.length - 1)) return;
  index = Math.max(0, Math.min(visibleQuestions.length - 1, index + delta));
  selected.clear();
  render();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function render() {
  updateVisibleQuestions();
  const q = QuizLogic.currentQuestion(visibleQuestions, index);
  if (!q) {
    submitted = false;
    $('questionIndex').textContent = 'NO QUESTIONS';
    $('questionProgress').style.width = '0%';
    $('domainBadge').textContent = '';
    $('multiHint').classList.add('hidden');
    $('dots').replaceChildren();
    $('keyboardHint').textContent = 'Try another topic, section, or question bank.';
    $('setChip').textContent = activeSet ? `SET ${String(activeSet.id).padStart(2, '0')}` : 'ALL SETS';
    $('questionStem').textContent = 'There are no questions in this selection. Try another topic, section, or question bank.';
    $('options').replaceChildren();
    $('questionCount').textContent = '0 questions';
    $('submit').disabled = true;
    $('feedback').classList.add('hidden');
    $('previous').disabled = true;
    $('next').disabled = true;
    renderScore();
    saveProgress(null);
    return;
  }
  const result = answered.get(answerKey(q));
  const checking = pendingAnswer === answerKey(q);
  submitted = Boolean(result);
  if (submitted) selected = new Set(result.selected);
  $('restart').disabled = pendingAnswer !== null;
  $('setChip').textContent = activeSet ? `SET ${String(activeSet.id).padStart(2, '0')}` : 'ALL SETS';
  $('questionIndex').textContent = activeSet ? `QUESTION ${q.number}` : `SET ${String(q.setId).padStart(2, '0')} · QUESTION ${q.number}`;
  $('questionCount').textContent = `${index + 1} / ${visibleQuestions.length}`;
  $('questionProgress').style.width = `${((index + 1) / visibleQuestions.length) * 100}%`;
  $('questionStem').textContent = q.stem;
  const domainIndex = data.domains.findIndex(domain => domain.id === q.domain);
  $('domainBadge').textContent = `SECTION ${domainIndex + 1}`;
  $('multiHint').classList.toggle('hidden', !q.multi);
  const options = $('options');
  options.replaceChildren();
  q.options.forEach((item) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'option';
    button.setAttribute('aria-pressed', selected.has(item.letter) ? 'true' : 'false');
    if (selected.has(item.letter)) button.classList.add('selected');
    if (submitted && result.correct.includes(item.letter)) button.classList.add('correct');
    else if (submitted && selected.has(item.letter)) button.classList.add('incorrect');
    button.innerHTML = `<span class="option-letter"></span><span class="option-text"></span>`;
    button.querySelector('.option-letter').textContent = item.letter;
    button.querySelector('.option-text').textContent = item.text;
    button.disabled = submitted || checking;
    button.addEventListener('click', () => {
      if (submitted) return;
      if (q.multi) selected.has(item.letter) ? selected.delete(item.letter) : selected.add(item.letter);
      else selected = new Set([item.letter]);
      render();
    });
    options.append(button);
  });
  $('submit').disabled = selected.size === 0 || submitted || pendingAnswer !== null;
  $('submit').innerHTML = submitted ? 'Answer checked <span>✓</span>' : 'Check answer <span>→</span>';
  $('keyboardHint').textContent = checking ? 'Checking your answer…' : submitted ? 'Answer checked. You can continue.' : 'Answer and check this question to unlock Next.';
  $('feedback').classList.toggle('hidden', !submitted);
  if (submitted) showFeedback(result);
  $('previous').disabled = index === 0;
  $('next').disabled = !QuizLogic.canMoveNext(answered.has(answerKey(q)), index === visibleQuestions.length - 1);
  renderDots();
  renderScore();
  saveProgress(q);
}

async function submitAnswer() {
  const q = QuizLogic.currentQuestion(visibleQuestions, index);
  if (!q || selected.size === 0 || pendingAnswer !== null || answered.has(answerKey(q))) return;

  const key = answerKey(q);
  const choices = [...selected];
  pendingAnswer = key;
  render();

  let failed = false;
  try {
    const response = await fetch('http://127.0.0.1:8082/api/score', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ setId: q.setId, number: q.number, selected: choices }),
    });
    if (!response.ok) throw new Error(`Scoring API returned HTTP ${response.status}`);

    const result = await response.json();
    if (typeof result.isCorrect !== 'boolean' || !Array.isArray(result.correct)) {
      throw new Error('Unexpected scoring response.');
    }
    answered.set(key, { ...result, selected: choices });
  } catch (error) {
    failed = true;
    console.error(error);
  } finally {
    pendingAnswer = null;
    $('restart').disabled = false;
    const current = QuizLogic.currentQuestion(visibleQuestions, index);
    const sameQuestion = current && answerKey(current) === key;
    if (failed && sameQuestion) selected = new Set(choices);
    render();
    if (failed && sameQuestion) {
      $('keyboardHint').textContent = 'Could not check your answer. Try again.';
    }
  }
}

function showFeedback(result) {
  const box = $('feedback');
  box.classList.toggle('wrong', !result.isCorrect);
  const letters = result.correct.join(', ');
  const heading = result.isCorrect ? 'Correct — nice work!' : 'Not quite — review the reasoning';
  const explanation = result.explanation || 'No explanation text was included for this question.';
  box.innerHTML = `<div class="feedback-heading"><span>${result.isCorrect ? '✓' : '!'}</span><span>${heading}</span></div><div class="correct-answer">Correct answer: <b></b></div><div class="explanation"></div>`;
  box.querySelector('.correct-answer b').textContent = letters;
  box.querySelector('.explanation').textContent = explanation;
}

function renderScore() {
  const visibleKeys = new Set(visibleQuestions.map(answerKey));
  const results = [...answered.entries()].filter(([key]) => visibleKeys.has(key)).map(([, result]) => result);
  const correct = results.filter(r => r.isCorrect).length;
  const pct = results.length ? Math.round(correct / results.length * 100) : 0;
  $('answeredCount').textContent = `${results.length} answered`;
  $('scorePercent').textContent = `${pct}%`;
  $('scoreDetail').textContent = `${correct} of ${results.length} answered correctly`;
  $('scoreBar').style.width = `${pct}%`;
}

function renderDots() {
  const holder = $('dots');
  holder.replaceChildren();
  const total = visibleQuestions.length;
  const start = Math.max(0, Math.min(index - 4, total - 9));
  for (let i = start; i < Math.min(total, start + 9); i++) {
    const dot = document.createElement('span');
    dot.className = 'dot' + (i === index ? ' active' : '') + (answered.has(answerKey(visibleQuestions[i])) ? ' done' : '');
    holder.append(dot);
  }
}

init().catch((error) => {
  console.error(error);
  document.querySelector('.content').innerHTML =
    '<h1>Couldn’t load the quiz</h1><p>Check that the Questions API is running on port 8081, then reload this page.</p>';
});
