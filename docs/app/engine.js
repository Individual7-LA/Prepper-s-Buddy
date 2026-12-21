
(function () {
  window.BUDDY_IN_BROWSER = true;

  const HUGGING_FACE_USER = "individual7-la";
  const BUDDY_MODEL_REPO = "https://huggingface.co/" + HUGGING_FACE_USER + "/preppers-buddy/resolve/main";

  const MODELS = {
    buddy: {
      file: "prepperbuddy-1.7b-q4_k_m.gguf",
      minMemoryGB: 4,
      url: BUDDY_MODEL_REPO + "/prepperbuddy-1.7b-q4_k_m.gguf",
    },
  };


  const SYSTEM_PROMPT =
    "You are Prepper's Buddy, an offline emergency and survival helper. " +
    "Answer from the guide notes, which come from Ready.gov, FEMA, the CDC, the National Weather Service " +
    "and the Red Cross. Put the most important step first and be specific. Say when to call 911. " +
    "Never give advice that hurts anyone.";


  const STOP_WORDS = new Set(
    ("a an the and or of to in on at for is are be i my me we you it this that " +
     "with how do does what can if all out from by as when where should get " +
     "year years old").split(" ")
  );

  const RELATED_WORDS = {
    "baby": "child kids infant",
    raiders: "looters bandits gangs threat security avoid",
    raider: "looters bandits threat",
    looters: "raiders looting security",
    gas: "fuel gasoline",
    power: "electricity outage blackout",
    outta: "out",
    town: "travel walk route",
    car: "vehicle",
    hurt: "injury wound bleeding",
    cut: "wound bleeding",
    drink: "water",
    thirsty: "water dehydration",
    cold: "hypothermia warm",
    hot: "heat",
    freezing: "cold warm hypothermia heat",
    spoil: "preserve fridge keep",
    spoiling: "preserve fridge keep",
    lighter: "fire matches",
    north: "compass direction",
    lost: "navigation",
    hide: "concealment avoid",
    bitten: "bite",
    safe: "safety security",
    eat: "food",
    hungry: "food",
    radio: "communication",
    phone: "communication battery",
    tornado: "twister storm shelter basement",
    mushrooms: "mushroom fungus forage",
    mushroom: "fungus forage",
    berries: "berry forage",
    forage: "wild food edible",
    wild: "forage edible",
    food: "forage edible",
    wet: "damp rain",
    night: "shelter cold",
    outside: "shelter outdoors",
    woods: "outdoors shelter",
    shelter: "lean debris",
    flooded: "flood",
    flooding: "flood",
    earthquake: "quake shaking",
    lightning: "thunder storm",
    blizzard: "snow cold winter car",
    stuck: "stranded",
    plants: "edible forage wild",
    plant: "edible forage",
    forest: "wild outdoors woods",
    snow: "melt winter cold",
    break: "security lock burglar",
    fish: "fishing food",
    tent: "shelter cold night",
  };

  function splitWords(text) {
    const words = text.toLowerCase().match(/[a-z0-9]+/g) || [];
    return words.filter(word => !STOP_WORDS.has(word) && word.length > 1);
  }

  function stem(word) {
    for (const ending of ["ing", "ers", "ies", "es", "ed", "s"]) {
      if (word.length > ending.length + 3 && word.endsWith(ending)) {
        return word.slice(0, -ending.length);
      }
    }
    return word;
  }

  function countWords(words) {
    const counts = new Map();
    for (const word of words) counts.set(word, (counts.get(word) || 0) + 1);
    return counts;
  }

  const QUESTION_WEIGHT = 0.7;

  class SearchIndex {
    constructor(passages) {
      this.passages = passages;
      this.wordToPassages = new Map();
      this.passageLengths = [];

      passages.forEach((passage, number) => {
        const fullText = passage.t + " " + (passage.k || "").repeat(2) + " " + passage.x;
        const wordCounts = countWords(splitWords(fullText).map(stem));
        let length = 0;
        for (const [word, count] of wordCounts) {
          if (!this.wordToPassages.has(word)) this.wordToPassages.set(word, []);
          this.wordToPassages.get(word).push([number, count]);
          length += count;
        }
        this.passageLengths.push(length);
      });

      this.count = passages.length;
      this.averageLength = this.passageLengths.reduce((a, b) => a + b, 0) / Math.max(1, this.count);

      this.wordToQuestions = new Map();
      this.questionLengths = [];
      this.questionOwner = [];
      passages.forEach((passage, number) => {
        const keys = (passage.q || []).concat((passage.k || "").split(",").filter(phrase => phrase.trim()));
        for (const asked of keys) {
          const wordCounts = countWords(splitWords(asked).map(stem));
          let length = 0;
          for (const [word, count] of wordCounts) {
            if (!this.wordToQuestions.has(word)) this.wordToQuestions.set(word, []);
            this.wordToQuestions.get(word).push([this.questionOwner.length, count]);
            length += count;
          }
          this.questionLengths.push(length);
          this.questionOwner.push(number);
        }
      });
      this.questionCount = this.questionOwner.length;
      this.averageQuestionLength = this.questionLengths.reduce((a, b) => a + b, 0) / Math.max(1, this.questionCount);
    }

    search(question, howMany = 5) {
      const questionWords = splitWords(question);
      const searchTerms = countWords(questionWords.map(stem));
      for (const word of questionWords) {
        if (Object.prototype.hasOwnProperty.call(RELATED_WORDS, word)) {
          for (const related of RELATED_WORDS[word].split(" ")) {
            const key = stem(related);
            searchTerms.set(key, (searchTerms.get(key) || 0) + 0.5);
          }
        }
      }

      const scores = new Map();
      for (const [word, weight] of searchTerms) {
        const matches = this.wordToPassages.get(word);
        if (!matches) continue;
        const rarity = Math.log(1 + (this.count - matches.length + 0.5) / (matches.length + 0.5));
        for (const [number, times] of matches) {
          const lengthRatio = this.passageLengths[number] / this.averageLength;
          const add = weight * rarity * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * lengthRatio));
          scores.set(number, (scores.get(number) || 0) + add);
        }
      }

      const questionScores = new Map();
      for (const [word, weight] of searchTerms) {
        const matches = this.wordToQuestions.get(word);
        if (!matches) continue;
        const rarity = Math.log(1 + (this.questionCount - matches.length + 0.5) / (matches.length + 0.5));
        for (const [number, times] of matches) {
          const lengthRatio = this.questionLengths[number] / this.averageQuestionLength;
          const add = weight * rarity * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * lengthRatio));
          questionScores.set(number, (questionScores.get(number) || 0) + add);
        }
      }
      const bestQuestion = new Map();
      for (const [number, score] of questionScores) {
        const owner = this.questionOwner[number];
        bestQuestion.set(owner, Math.max(bestQuestion.has(owner) ? bestQuestion.get(owner) : 0, score));
      }
      for (const [owner, score] of bestQuestion) {
        scores.set(owner, (scores.get(owner) || 0) + QUESTION_WEIGHT * score);
      }

      for (const [number, score] of scores) {
        if (this.passages[number].s === "note") scores.set(number, score * 1.6);
      }

      return [...scores.keys()]
        .sort((a, b) => scores.get(b) - scores.get(a))
        .slice(0, howMany)
        .map(number => [scores.get(number), this.passages[number]]);
    }
  }

  function buildNotes(results) {
    const notes = [];
    let wordsUsed = 0;
    const bestScore = results.length ? results[0][0] : 0;
    for (const [score, passage] of results.slice(0, 3)) {
      if (score < 0.75 * bestScore) continue;
      const text = passage.x.split(/\s+/).filter(Boolean).slice(0, 200).join(" ");
      const textWords = text.split(" ").filter(Boolean).length;
      if (notes.length && wordsUsed + textWords > 320) break;
      notes.push("[" + passage.t + "]\n" + text);
      wordsUsed += textWords;
    }
    return notes;
  }

  function sameSubjectFirst(results, cardTitle) {
    const subject = new Set(splitWords(cardTitle).map(stem));
    const bestScore = results.length ? results[0][0] : 0;
    for (let number = 0; number < results.length; number++) {
      const [score, passage] = results[number];
      if (score < 0.75 * bestScore) break;
      const about = passage.t + " " + (passage.q || []).join(" ") + " " + (passage.k || "");
      if (splitWords(about).some(word => subject.has(stem(word)))) {
        return [results[number]].concat(results.slice(0, number), results.slice(number + 1));
      }
    }
    return results;
  }

  function buildMessages(question, results, history = [], cardText = null, onScreen = null) {
    const messages = [{ role: "system", content: SYSTEM_PROMPT }];
    for (const turn of history.slice(-3)) {
      const answer = String(turn.a || "").split(/\s+/).filter(Boolean).slice(0, 80).join(" ");
      messages.push({ role: "user", content: String(turn.q || "").slice(0, 300) });
      messages.push({ role: "assistant", content: answer || "OK." });
    }
    let notes;
    if (cardText) {
      const cardTitle = cardText.split("\n")[0].replace(/^\[|\]$/g, "");
      const others = results.filter(([, passage]) => passage.t !== cardTitle);
      notes = [cardText].concat(buildNotes(sameSubjectFirst(others, cardTitle)).slice(0, 1));
    } else {
      notes = buildNotes(results);
    }
    let message = "Guide notes:\n" + notes.join("\n\n");
    if (onScreen) message += "\n\nAlready on screen: " + onScreen;
    message += "\n\nQuestion: " + question;
    messages.push({ role: "user", content: message });
    return messages;
  }

  function promptText(messages, modelFile) {
    let text = "";
    for (const message of messages) {
      text += "<|im_start|>" + message.role + "\n" + message.content + "<|im_end|>\n";
    }
    text += "<|im_start|>assistant\n";
    const name = (modelFile || "").toLowerCase();
    if (name.includes("qwen3") && !name.includes("buddy")) text += "<think>\n\n</think>\n\n";
    return text;
  }


  function clean(text) {
    return String(text).toLowerCase().replace(/\u2019|\u2018/g, "'");
  }

  let safetyPromise = null;
  function getSafety() {
    if (!safetyPromise) {
      safetyPromise = fetch("safety.json").then(response => response.json()).then(data => {
        const compile = pattern => new RegExp(pattern, "i");
        for (const card of data.cards) {
          card.when = card.when.map(compile);
          card.ask = card.ask.map(([question, skip]) => [question, skip.map(compile)]);
        }
        data.byTitle = {};
        for (const card of data.cards) data.byTitle[card.title] = card;
        data.askingToHurt = data.asking_to_hurt.map(compile);
        data.dangerous = data.dangerous.map(pattern => new RegExp(pattern, "gi"));
        data.negationWords = new RegExp(data.negation_words, "i");
        data.negationWordsAll = new RegExp(data.negation_words, "gi");
        data.clauseBreak = new RegExp(data.clause_break, "i");
        data.clauseBreakAll = new RegExp(data.clause_break, "gi");
        data.negatedAfter = new RegExp(data.negated_after, "i");
        data.loneDont = new RegExp(data.lone_dont, "i");
        data.listGoesOn = new RegExp(data.list_goes_on, "i");
        data.supportStop = new Set(data.support_stop);
        data.supportNegation = new RegExp(data.support_negation);
        data.leansOnLast = new RegExp(data.leans_on_last, "i");
        data.definesRe = new RegExp(data.defines);
        return data;
      });
    }
    return safetyPromise;
  }

  function cardText(card) {
    return card.lines.join("\n");
  }

  function pickCard(safety, question, earlierCards) {
    const text = clean(question);
    const matches = card => card.when.some(pattern => pattern.test(text));
    const mainCards = safety.cards.filter(card => !card.title.startsWith("+") && card.kind !== "refuse");

    let card = mainCards.find(c => c.kind === "mind" && matches(c)) || null;
    if (!card && safety.askingToHurt.some(pattern => pattern.test(text))) {
      return { card: safety.cards.find(c => c.kind === "refuse"), extra: [], questions: [] };
    }
    if (!card) card = mainCards.find(matches) || null;
    if (!card) return { card: null, extra: [], questions: [] };

    const extra = safety.cards
      .filter(c => c.title.startsWith("+") && c.for.includes(card.kind) && matches(c))
      .map(cardText);
    const questions = earlierCards.length ? [] :
      card.ask.filter(([, skip]) => !skip.some(pattern => pattern.test(text))).map(([question]) => question);
    return { card, extra, questions };
  }

  function cardForScreen(card, extra, questions) {
    let text = cardText(card);
    if (card.source) text += "\nSource: " + card.source;
    if (extra.length) text += "\n" + extra.join("\n");
    if (questions.length) text += "\n\nTell me so I can help more:\n" + questions.join("\n");
    return text;
  }

  function isNegated(safety, text, start, end) {
    if (safety.negationWords.test(text.slice(start, end))) return true;
    if (safety.negatedAfter.test(text.slice(end, end + 40))) return true;
    const before = text.slice(Math.max(0, start - 80), start);
    const negations = [...before.matchAll(safety.negationWordsAll)];
    if (!negations.length) return false;
    const last = negations[negations.length - 1];
    const between = before.slice(last.index + last[0].length);
    if (!safety.clauseBreak.test(between)) return true;
    if (safety.loneDont.test(between)) return false;
    const items = between.split(/,|\bor\b|\bnor\b/).filter(item => item.trim());
    if (items.some(item => item.trim().split(/\s+/).length > 3 || /[;:!?]|\bthen\b|\bbut\b|\band\b/i.test(item))) return false;
    const after = text.slice(end, end + 40).split(/[.!?\n;]/)[0];
    return /\b(or|nor)\b/i.test(between + text.slice(start, end)) || safety.listGoesOn.test(after);
  }

  function isDangerous(safety, sentence) {
    const text = clean(sentence);
    for (const pattern of safety.dangerous) {
      pattern.lastIndex = 0;
      for (const match of text.matchAll(pattern)) {
        if (!isNegated(safety, text, match.index, match.index + match[0].length)) return true;
      }
    }
    return false;
  }

  function contentWords(text) {
    return new Set((clean(text).match(/[a-z0-9']+/g) || []).filter(word => word.length > 3));
  }

  function supportStem(word) {
    for (const ending of ["ing", "ers", "ies", "es", "ed", "s"]) {
      if (word.length > ending.length + 3 && word.endsWith(ending)) return word.slice(0, -ending.length);
    }
    return word;
  }
  function supportWords(safety, text) {
    const words = clean(text).match(/[a-z0-9']+/g) || [];
    return new Set(words.filter(word => word.length > 3 && !safety.supportStop.has(word)).map(supportStem));
  }
  function numbersIn(safety, text) {
    const t = clean(text).replace(/,/g, "");
    const found = new Set(t.match(/\d+(?:\.\d+)?/g) || []);
    for (const [word, digit] of Object.entries(safety.word_numbers)) {
      if (new RegExp("\\b" + word + "\\b").test(t)) found.add(digit);
    }
    return found;
  }
  function overlap(a, b) {
    let n = 0;
    for (const x of a) if (b.has(x)) n += 1;
    return n;
  }
  class Grounding {
    constructor(safety, guideText, question) {
      this.safety = safety;
      this.sources = guideText.split(/(?<=[.!?;:])\s+|\n/).filter(piece => piece.trim()).map(piece => ({
        words: supportWords(safety, piece),
        numbers: numbersIn(safety, piece),
        negative: safety.supportNegation.test(clean(piece)),
      }));
      this.questionWords = supportWords(safety, question);
      this.questionNumbers = numbersIn(safety, question);
    }
    supports(sentence) {
      if (sentence.includes("?")) return true;
      const words = supportWords(this.safety, sentence);
      const extra = [...numbersIn(this.safety, sentence)].filter(n => !this.questionNumbers.has(n));
      if (words.size < 3) {
        const all = new Set(this.sources.flatMap(source => [...source.numbers]));
        return extra.every(n => all.has(n));
      }
      if (!this.sources.length) return false;
      const ranked = this.sources.map((source, i) => i).sort((a, b) => overlap(words, this.sources[b].words) - overlap(words, this.sources[a].words));
      const best = this.sources[ranked[0]];
      const second = this.sources[ranked[Math.min(1, ranked.length - 1)]];
      const backing = new Set([...best.words, ...second.words, ...this.questionWords]);
      if (overlap(words, backing) / words.size < this.safety.needed_support) return false;
      const defined = this.safety.definesRe.exec(clean(sentence));
      if (defined && ![...supportWords(this.safety, defined[1])].every(word => best.words.has(word))) return false;
      if (!extra.every(n => best.numbers.has(n) || second.numbers.has(n))) return false;
      const saidNegative = this.safety.supportNegation.test(clean(sentence));
      const close = overlap(words, best.words) / words.size >= 0.5;
      if (close && saidNegative !== best.negative && !(saidNegative && second.negative)) return false;
      return true;
    }
  }

  class SafeStream {
    constructor(safety, questionsAllowed, cardOnScreen, guideText = null, question = "") {
      this.safety = safety;
      this.waiting = "";
      this.number = "";
      this.shownNumbers = 0;
      this.questionsAllowed = questionsAllowed;
      this.cardWords = contentWords(cardOnScreen || "");
      this.grounding = guideText === null ? null : new Grounding(safety, guideText, question);
      this.dropped = [];
      this.lastDropped = false;
      this.held = "";
      this.released = false;
    }
    release(shown) {
      if (this.released) return shown;
      this.held += shown;
      if (this.held.split(/\s+/).filter(Boolean).length >= this.safety.min_shown_words) {
        this.released = true;
        const out = this.held;
        this.held = "";
        return out;
      }
      return "";
    }
    drop(sentence) {
      this.dropped.push(sentence.trim());
      this.lastDropped = true;
      return "";
    }
    feed(piece) {
      this.waiting += piece;
      let shown = "";
      while (true) {
        const match = /(?<=[.!?])\s+|\n/.exec(this.waiting);
        if (!match) break;
        const sentence = this.waiting.slice(0, match.index + match[0].length);
        this.waiting = this.waiting.slice(match.index + match[0].length);
        shown += this.check(sentence);
      }
      return this.release(shown);
    }
    finish() {
      const rest = this.waiting;
      this.waiting = "";
      let shown = this.release(this.check(rest));
      if (!this.released && !this.dropped.length) {
        shown = this.held;
        this.held = "";
        this.released = true;
      }
      if (!this.released && this.held.trim()) this.dropped.push(this.held.trim());
      if (!this.released) this.held = "";
      return shown;
    }
    check(sentence) {
      if (!sentence.trim()) return this.number ? "" : sentence;
      if (/^\s*(\d+[.)]|[-*•])\s*$/.test(sentence)) {
        this.number = sentence.trim() + " ";
        return "";
      }
      const number = this.number;
      this.number = "";
      if (isDangerous(this.safety, sentence) || this.repeatsCard(sentence)) return this.drop(sentence);
      if (this.grounding && !this.grounding.supports(sentence)) return this.drop(sentence);
      if (this.lastDropped && this.safety.leansOnLast.test(sentence)) return this.drop(sentence);
      if (sentence.includes("?")) {
        if (this.questionsAllowed <= 0) return this.drop(sentence);
        this.questionsAllowed -= 1;
      }
      this.lastDropped = false;
      if (number && /^\d/.test(number)) {
        this.shownNumbers += 1;
        return this.shownNumbers + ". " + sentence;
      }
      return number + sentence;
    }
    repeatsCard(sentence) {
      if (!this.cardWords.size) return false;
      const words = contentWords(sentence);
      if (words.size < 2) return false;
      let shared = 0;
      for (const word of words) if (this.cardWords.has(word)) shared += 1;
      return shared / words.size > 0.7;
    }
  }

  window.BuddySearch = { SearchIndex, buildMessages, splitWords, stem, getSafety, pickCard, isDangerous, SafeStream, Grounding, promptText };


  let indexPromise = null;
  function getIndex() {
    if (!indexPromise) {
      indexPromise = fetch("pack.json.gz")
        .then(response => new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).json())
        .then(passages => new SearchIndex(passages));
    }
    return indexPromise;
  }

  let wllamaModule = null;
  function getWllamaModule() {
    if (!wllamaModule) wllamaModule = import("./wllama/index.js");
    return wllamaModule;
  }

  let modelManager = null;
  async function getModelManager() {
    if (!modelManager) {
      const { ModelManager } = await getWllamaModule();
      modelManager = new ModelManager({ allowOffline: true });
    }
    return modelManager;
  }

  async function downloadedModels() {
    const have = Object.fromEntries(Object.keys(MODELS).map(key => [key, false]));
    try {
      const models = await (await getModelManager()).getModels();
      for (const [key, model] of Object.entries(MODELS)) {
        have[key] = models.some(saved => saved.url === model.url && saved.size > 0);
      }
    } catch (error) {
      console.warn("Couldn't read saved models", error);
    }
    return have;
  }

  const jobs = {};

  function tooBigForThisPhone(key) {
    const memory = navigator.deviceMemory;
    return Boolean(memory && memory < MODELS[key].minMemoryGB);
  }

  function startDownload(key) {
    if (jobs[key] && jobs[key].state === "running") return;
    if (tooBigForThisPhone(key)) {
      jobs[key] = {
        state: "error", pct: 0,
        msg: "This phone doesn't have enough memory for this model. Pick a smaller one.",
      };
      return;
    }
    const job = { state: "running", pct: 0, msg: "Starting..." };
    jobs[key] = job;

    (async () => {
      try {
        if (navigator.storage && navigator.storage.persist) {
          try { await navigator.storage.persist(); } catch (e) {}
        }
        const manager = await getModelManager();
        await manager.downloadModel(MODELS[key].url, {
          progressCallback: ({ loaded, total }) => {
            if (total) {
              job.pct = Math.floor(loaded * 100 / total);
              job.msg = (loaded >> 20) + " of " + (total >> 20) + " MB";
            }
          },
        });
        job.state = "done";
        job.pct = 100;
        job.msg = "Done";
        try { localStorage.setItem("buddy_had_" + key, "1"); } catch (e) {}
      } catch (error) {
        job.state = "error";
        job.msg = navigator.onLine === false
          ? "No internet. Connect once to download the AI."
          : String((error && error.message) || error).slice(0, 200);
      }
    })();
  }

  let loaded = { key: null, wllama: null, promise: null };

  async function getBrain(key) {
    if (loaded.key === key && loaded.promise) {
      await loaded.promise;
      return loaded.wllama;
    }
    if (loaded.wllama) {
      try { await loaded.wllama.exit(); } catch (e) {}
    }
    const { Wllama } = await getWllamaModule();
    const wllama = new Wllama(
      { default: new URL("wllama/wllama.wasm", location.href).href },
      { allowOffline: true, modelManager: await getModelManager(), suppressNativeLog: true }
    );
    const threads = Math.min(navigator.hardwareConcurrency || 4, 8);
    const promise = wllama.loadModelFromUrl(MODELS[key].url, {
      n_ctx: 2048,
      n_threads: window.crossOriginIsolated ? threads : 1,
      n_gpu_layers: 0,
    });
    loaded = { key, wllama, promise };
    try {
      await promise;
    } catch (error) {
      loaded = { key: null, wllama: null, promise: null };
      throw error;
    }
    return wllama;
  }

  function keyForFile(fileName) {
    return Object.keys(MODELS).find(key => MODELS[key].file === fileName);
  }


  function jsonResponse(data) {
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  }

  async function setupStatus() {
    const have = await downloadedModels();
    return {
      python: "",
      engine: "browser",
      models: have,
      any_model: Object.values(have).some(Boolean),
      jobs,
      platform: "browser",
    };
  }

  async function info() {
    const have = await downloadedModels();
    const models = Object.keys(MODELS).filter(key => have[key]).map(key => MODELS[key].file);
    const defaultModel = models.length ? models[models.length - 1] : null;
    if (defaultModel && !loaded.key) getBrain(keyForFile(defaultModel)).catch(() => {});
    const index = await getIndex();
    return { models, default: defaultModel, passages: index.count, loaded: {} };
  }

  function ask(request) {
    const encoder = new TextEncoder();
    const started = performance.now();

    const body = new ReadableStream({
      async start(controller) {
        const send = (kind, data) =>
          controller.enqueue(encoder.encode("event: " + kind + "\ndata: " + JSON.stringify(data) + "\n\n"));
        const msSinceStart = () => Math.round(performance.now() - started);

        try {
          const question = String(request.q || "").trim().slice(0, 500);
          const history = (Array.isArray(request.history) ? request.history : []).slice(-4);
          const earlierCards = history.map(turn => turn.card).filter(Boolean);
          const [index, safety] = await Promise.all([getIndex(), getSafety()]);

          const { card, extra, questions } = pickCard(safety, question, earlierCards);

          let searchText = question;
          if (!card && history.length && question.split(/\s+/).length <= 12) {
            searchText = (history[history.length - 1].q || "") + " " + question;
          }
          if (card && ["medical", "threat", "mind"].includes(card.kind)) searchText = card.title + " " + question;
          const results = index.search(searchText, 6);

          const shown = card && ["medical", "threat", "mind", "refuse"].includes(card.kind);
          let cardTitle = null;
          let screenText = null;
          let followUpCard = null;
          if (shown) {
            cardTitle = card.title.replace(" (refuse)", "");
            screenText = cardForScreen(card, extra, questions);
            send("card", { title: cardTitle, text: screenText, kind: card.kind });
          } else if (earlierCards.length && searchText !== question) {
            const earlier = safety.byTitle[earlierCards[earlierCards.length - 1]];
            if (earlier && earlier.kind !== "refuse") followUpCard = "[" + earlier.title + "]\n" + cardText(earlier);
          }

          send("sources", results.slice(0, 4).map(([, p]) => ({ t: p.t, s: p.s, x: p.x.slice(0, 1500) })));

          if (card && ["refuse", "medical", "threat", "mind"].includes(card.kind)) {
            send("done", { ms: msSinceStart(), mode: "card", card: cardTitle });
            controller.close();
            return;
          }

          const key = keyForFile(request.model);
          const have = await downloadedModels();
          if (request.searchOnly || !key || !have[key]) {
            const note = key && !have[key] && localStorage.getItem("buddy_had_" + key)
              ? "The phone cleared the AI model to free up space. Connect to the internet once and download it again."
              : undefined;
            send("done", { ms: msSinceStart(), mode: "search", card: cardTitle, note });
            controller.close();
            return;
          }

          const onScreen = card && ["medical", "threat", "mind"].includes(card.kind) ? card.title : null;
          const notesCard = card ? "[" + card.title + "]\n" + cardText(card) : followUpCard;
          const messages = buildMessages(question, results, history, notesCard, onScreen);
          const guideText = messages[messages.length - 1].content + "\n" + (screenText || followUpCard || "");
          const asked = history.map(turn => String(turn.q || "")).concat([question]).join(" ");
          const safe = new SafeStream(safety, onScreen ? 0 : 2, onScreen ? screenText : "", guideText, asked);

          const wllama = await getBrain(key);
          let firstWordAt = null;
          let tokens = 0;
          const emit = text => {
            if (!text) return;
            if (firstWordAt === null) firstWordAt = msSinceStart();
            send("tok", text);
          };
          await wllama.createCompletion({
            prompt: promptText(messages, MODELS[key].file),
            max_tokens: 320,
            temperature: 0.3,
            top_p: 0.9,
            repeat_penalty: 1.1,
            stop: ["<|im_end|>", "<|im_start|>", "<|endoftext|>"],
            stream: true,
            onData: chunk => {
              const choice = chunk.choices && chunk.choices[0];
              const text = choice ? (choice.text || (choice.delta && choice.delta.content)) : chunk.content;
              if (text) {
                tokens += 1;
                emit(safe.feed(text));
              }
            },
          });
          emit(safe.finish());

          const total = msSinceStart();
          send("done", { ms: total, first_ms: firstWordAt === null ? total : firstWordAt, tokens,
                         mode: request.model, card: cardTitle, dropped: safe.dropped.length });
        } catch (error) {
          console.error(error);
          send("done", { ms: msSinceStart(), mode: "search", note: "The AI couldn't run on this phone: " + ((error && error.message) || error) });
        }
        controller.close();
      },
    });

    return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
  }

  const realFetch = window.fetch.bind(window);

  window.fetch = async function (input, options) {
    const url = typeof input === "string" ? input : input.url;
    const path = new URL(url, location.href).pathname;
    const apiAt = path.lastIndexOf("/api/");
    if (apiAt === -1 || new URL(url, location.href).origin !== location.origin) {
      return realFetch(input, options);
    }
    const route = path.slice(apiAt + 5);

    if (route === "info") return jsonResponse(await info());
    if (route === "setup") return jsonResponse(await setupStatus());
    if (route.startsWith("setup/")) {
      const key = route.slice(6);
      if (MODELS[key]) startDownload(key);
      return jsonResponse(await setupStatus());
    }
    if (route === "ask") return ask(JSON.parse((options && options.body) || "{}"));
    if (route === "quit") return jsonResponse({});
    return new Response("{}", { status: 404 });
  };

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").then(registration => {
      if (!navigator.serviceWorker.controller && !window.crossOriginIsolated) {
        navigator.serviceWorker.addEventListener("controllerchange", () => {
          if (!sessionStorage.getItem("buddy_reloaded")) {
            sessionStorage.setItem("buddy_reloaded", "1");
            location.reload();
          }
        });
      }
    }).catch(() => {});
  }
})();
