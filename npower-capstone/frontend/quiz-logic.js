(function (root, factory) {
  const logic = factory();
  if (typeof module === 'object' && module.exports) module.exports = logic;
  root.QuizLogic = logic;
})(globalThis, function () {
  function filterQuestions(questions, domain, topic = 'all') {
    if (domain === 'all' && topic === 'all') return questions;
    return questions.filter(question => (domain === 'all' || question.domain === domain) &&
      (topic === 'all' || (question.topics || []).includes(topic)));
  }

  function currentQuestion(questions, index) {
    return Number.isInteger(index) && index >= 0 ? (questions[index] || null) : null;
  }

  function canMoveNext(isAnswered, isLastQuestion) {
    return Boolean(isAnswered) && !isLastQuestion;
  }

  function isCorrect(selectedLetters, correctLetters) {
    const selected = new Set(selectedLetters);
    const correct = new Set(correctLetters);
    return selected.size === correct.size && [...correct].every(letter => selected.has(letter));
  }

  return { filterQuestions, currentQuestion, canMoveNext, isCorrect };
});
