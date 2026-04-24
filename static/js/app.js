const essayInput = document.getElementById("essay-input");
const topicInput = document.getElementById("topic-input");
const evaluateBtn = document.getElementById("evaluate-btn");
const statusMessage = document.getElementById("status-message");

if (essayInput && evaluateBtn && statusMessage) {
  const metricMap = {
    words: document.getElementById("metric-words"),
    sentences: document.getElementById("metric-sentences"),
    vocab: document.getElementById("metric-vocab"),
    readability: document.getElementById("metric-readability"),
    grammarErrors: document.getElementById("metric-grammar-errors"),
    spellingErrors: document.getElementById("metric-spelling-errors"),
  };

  const scoreMap = {
    final: document.getElementById("final-score"),
    grammar: document.getElementById("score-grammar"),
    coherence: document.getElementById("score-coherence"),
    vocabulary: document.getElementById("score-vocabulary"),
    relevance: document.getElementById("score-relevance"),
    barGrammar: document.getElementById("bar-grammar"),
    barCoherence: document.getElementById("bar-coherence"),
    barVocabulary: document.getElementById("bar-vocabulary"),
    barRelevance: document.getElementById("bar-relevance"),
  };

  const semanticMap = {
    topic: document.getElementById("semantic-topic"),
    relevance: document.getElementById("semantic-relevance"),
    note: document.getElementById("semantic-note"),
  };

  const listTargets = {
    identifiedErrors: document.getElementById("identified-errors"),
    suggestedCorrections: document.getElementById("suggested-corrections"),
    overallFeedback: document.getElementById("overall-feedback"),
  };

  function setStatus(message, isError = false) {
    statusMessage.textContent = message;
    statusMessage.classList.toggle("is-error", isError);
  }

  function populateList(element, items) {
    element.innerHTML = "";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      element.appendChild(li);
    });
  }

  function updateResults(data) {
    const { metrics, scores, feedback } = data;

    scoreMap.final.textContent = scores.final.toFixed(1);
    scoreMap.grammar.textContent = scores.grammar_accuracy.toFixed(1);
    scoreMap.coherence.textContent = scores.coherence.toFixed(1);
    scoreMap.vocabulary.textContent = scores.vocabulary.toFixed(1);
    scoreMap.relevance.textContent = scores.relevance.toFixed(1);

    scoreMap.barGrammar.style.width = `${scores.grammar_accuracy}%`;
    scoreMap.barCoherence.style.width = `${scores.coherence}%`;
    scoreMap.barVocabulary.style.width = `${scores.vocabulary}%`;
    scoreMap.barRelevance.style.width = `${scores.relevance}%`;

    metricMap.words.textContent = metrics.word_count;
    metricMap.sentences.textContent = metrics.sentence_count;
    metricMap.vocab.textContent = `${metrics.vocabulary_richness}%`;
    metricMap.readability.textContent = metrics.readability_score;
    metricMap.grammarErrors.textContent = metrics.grammar_error_count;
    metricMap.spellingErrors.textContent = metrics.spelling_error_count;

    semanticMap.topic.textContent = feedback.semantic_summary.detected_topic;
    semanticMap.relevance.textContent = `${feedback.semantic_summary.contextual_relevance}%`;
    semanticMap.note.textContent = feedback.semantic_summary.semantic_note;

    populateList(listTargets.identifiedErrors, feedback.identified_errors);
    populateList(listTargets.suggestedCorrections, feedback.suggested_corrections);
    populateList(listTargets.overallFeedback, feedback.overall_feedback);
  }

  function handleInputState() {
    const length = essayInput.value.trim().length;
    evaluateBtn.disabled = length < 50;
    if (length === 0) {
      setStatus("Enter at least 50 characters to unlock evaluation.");
      return;
    }
    if (length < 50) {
      setStatus(`Add ${50 - length} more characters to start the analysis.`);
      return;
    }
    setStatus("Ready to evaluate. The dashboard will populate with full results.");
  }

  essayInput.addEventListener("input", handleInputState);

  evaluateBtn.addEventListener("click", async () => {
    const essay = essayInput.value.trim();
    const topic = topicInput ? topicInput.value.trim() : "";

    if (essay.length < 50) {
      setStatus("Please enter a longer essay before evaluating.", true);
      return;
    }

    evaluateBtn.disabled = true;
    evaluateBtn.textContent = "Evaluating...";
    setStatus("Analyzing essay, extracting features, and generating feedback...");

    try {
      const response = await fetch("/api/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ essay, topic }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Something went wrong while evaluating the essay.");
      }

      updateResults(data);
      setStatus("Evaluation complete. Your score, corrections, and semantic feedback are ready.");
    } catch (error) {
      setStatus(error.message, true);
    } finally {
      evaluateBtn.disabled = false;
      evaluateBtn.textContent = "Evaluate Essay";
    }
  });

  handleInputState();
}
