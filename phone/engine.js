// Prepper's Buddy running entirely in the phone's browser.
//
// The app screen (index.html) talks to "api/..." addresses. On a PC, buddy.py answers
// those. In the phone web app there's no buddy.py, so this file answers them instead:
// it searches the field guide here, and runs the AI here with wllama (llama.cpp built
// for the browser). The AI model is downloaded once and kept on the phone, so after
// that everything works with no signal.

(function () {
  window.BUDDY_IN_BROWSER = true;

  const MODELS = {
    fast: {
      file: "qwen2.5-0.5b-instruct-q4_k_m.gguf",
      url: "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf",
    },
    smart: {
      file: "qwen2.5-1.5b-instruct-q4_k_m.gguf",
      url: "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    },
  };

  const SYSTEM_PROMPT =
    "You are Prepper's Buddy, a calm, practical survival expert helping someone in a real emergency. " +
    "Answer the question directly using the notes. Give clear numbered steps, most important first. " +
    "Be specific (amounts, times, distances). Only include steps that fit the question. Keep it under 150 words. " +
    "Put safety first: avoid danger, avoid fights, and say when to get medical help. " +
    "If the notes don't cover something, use common sense and say you're not sure.";

  // ------------------------------------------------------------------
  //  Search (the same as SearchIndex in buddy.py)
  // ------------------------------------------------------------------

  const STOP_WORDS = new Set(
    ("a an the and or of to in on at for is are be i my me we you it this that " +
     "with how do does what can if all out from by as when where should get").split(" ")
  );

  const RELATED_WORDS = {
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

      for (const [number, score] of scores) {
        if (this.passages[number].s === "note") scores.set(number, score * 1.6);
      }

      return [...scores.keys()]
        .sort((a, b) => scores.get(b) - scores.get(a))
        .slice(0, howMany)
        .map(number => [scores.get(number), this.passages[number]]);
    }
  }

  function buildMessages(question, results) {
    const notes = [];
    let wordsUsed = 0;
    const bestScore = results.length ? results[0][0] : 0;

    for (const [score, passage] of results.slice(0, 3)) {
      if (score < 0.55 * bestScore) continue;
      const wordLimit = passage.s === "note" ? 260 : 120;
      const text = passage.x.split(/\s+/).filter(Boolean).slice(0, wordLimit).join(" ");
      const textWords = text.split(" ").filter(Boolean).length;
      if (wordsUsed + textWords > 420) break;
      notes.push("[" + passage.t + "]\n" + text);
      wordsUsed += textWords;
    }

    return [
      { role: "system", content: SYSTEM_PROMPT },
      { role: "user", content: "Notes:\n" + notes.join("\n\n") + "\n\nQuestion: " + question },
    ];
  }

  // Exported for tests.
  window.BuddySearch = { SearchIndex, buildMessages, splitWords, stem };

  // ------------------------------------------------------------------
  //  The field guide pack and the AI
  // ------------------------------------------------------------------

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

  // Which models are fully downloaded and kept on this phone.
  async function downloadedModels() {
    const have = { fast: false, smart: false };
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

  function startDownload(key) {
    if (jobs[key] && jobs[key].state === "running") return;
    const job = { state: "running", pct: 0, msg: "Starting..." };
    jobs[key] = job;

    (async () => {
      try {
        // Ask the browser to keep the model even when the phone is low on space.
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
    // Use every CPU core (wllama's default is half, which was 2x slower in tests),
    // and the CPU only: phone GPUs in the browser are hit and miss.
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

  // ------------------------------------------------------------------
  //  Answering the app screen's "api/..." requests
  // ------------------------------------------------------------------

  function jsonResponse(data) {
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  }

  async function setupStatus() {
    const have = await downloadedModels();
    return {
      python: "",
      engine: "browser",
      models: have,
      any_model: have.fast || have.smart,
      jobs,
      platform: "browser",
    };
  }

  async function info() {
    const have = await downloadedModels();
    const models = Object.keys(MODELS).filter(key => have[key]).map(key => MODELS[key].file);
    // Phones get the Fast AI by default; it's quick enough to be useful.
    const defaultModel = have.fast ? MODELS.fast.file : (models[0] || null);
    // Start loading the AI now, so the first answer comes sooner.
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
          const index = await getIndex();
          const results = index.search(question, 6);
          send("sources", results.slice(0, 4).map(([, p]) => ({ t: p.t, s: p.s, x: p.x.slice(0, 1500) })));

          const key = keyForFile(request.model);
          const have = await downloadedModels();
          if (request.searchOnly || !key || !have[key]) {
            send("done", { ms: msSinceStart(), mode: "search" });
            controller.close();
            return;
          }

          const wllama = await getBrain(key);
          let firstWordAt = null;
          let tokens = 0;
          await wllama.createChatCompletion({
            messages: buildMessages(question, results),
            max_tokens: 300,
            temperature: 0.3,
            top_p: 0.9,
            penalty_repeat: 1.1,
            stream: true,
            onData: chunk => {
              const text = chunk.choices && chunk.choices[0] && chunk.choices[0].delta && chunk.choices[0].delta.content;
              if (text) {
                if (firstWordAt === null) firstWordAt = msSinceStart();
                tokens += 1;
                send("tok", text);
              }
            },
          });

          const total = msSinceStart();
          send("done", { ms: total, first_ms: firstWordAt === null ? total : firstWordAt, tokens, mode: request.model });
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

  // Keep the app (screen, field guide, AI engine) for offline use.
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").then(registration => {
      // The first visit has no service worker yet, so the AI runs on one CPU core.
      // Reload once it's active, so it can use all of them.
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
