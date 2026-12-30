package app.preppersbuddy;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class Guide {
    public static final String SYSTEM_PROMPT =
        "You are Prepper's Buddy, an offline emergency and survival helper. "
        + "Answer from the guide notes, which come from Ready.gov, FEMA, the CDC, the National Weather Service "
        + "and the Red Cross. Put the most important step first and be specific. Say when to call 911. "
        + "Never give advice that hurts anyone. "
        + "When the notes have an emergency card's steps, only reword those steps and add no new ones. "
        + "This app only covers disasters. Never give medical or first-aid advice: if someone is hurt or sick, say to call 911.";

    static final Set<String> STOP_WORDS = new HashSet<>(Arrays.asList((
        "a an the and or of to in on at for is are be i my me we you it this that "
        + "with how do does what can if all out from by as when where should get "
        + "year years old").split(" ")));

    static final Map<String, String> RELATED_WORDS = new HashMap<>();
    static {
        String[] pairs = {
            "baby", "child kids infant",
            "raiders", "looters bandits gangs threat security avoid",
            "raider", "looters bandits threat",
            "looters", "raiders looting security",
            "gas", "fuel gasoline",
            "power", "electricity outage blackout",
            "outta", "out",
            "town", "travel walk route",
            "car", "vehicle",
            "hurt", "injury wound bleeding",
            "cut", "wound bleeding",
            "drink", "water",
            "thirsty", "water dehydration",
            "cold", "hypothermia warm",
            "hot", "heat",
            "freezing", "cold warm hypothermia heat",
            "spoil", "preserve fridge keep",
            "spoiling", "preserve fridge keep",
            "lighter", "fire matches",
            "north", "compass direction",
            "lost", "navigation",
            "hide", "concealment avoid",
            "bitten", "bite",
            "safe", "safety security",
            "eat", "food",
            "hungry", "food",
            "radio", "communication",
            "phone", "communication battery",
            "tornado", "twister storm shelter basement",
            "mushrooms", "mushroom fungus forage",
            "mushroom", "fungus forage",
            "berries", "berry forage",
            "forage", "wild food edible",
            "wild", "forage edible",
            "food", "forage edible",
            "wet", "damp rain",
            "night", "shelter cold",
            "outside", "shelter outdoors",
            "woods", "outdoors shelter",
            "shelter", "lean debris",
            "flooded", "flood",
            "flooding", "flood",
            "earthquake", "quake shaking",
            "lightning", "thunder storm",
            "blizzard", "snow cold winter car",
            "stuck", "stranded",
            "plants", "edible forage wild",
            "plant", "edible forage",
            "forest", "wild outdoors woods",
            "snow", "melt winter cold",
            "break", "security lock burglar",
            "fish", "fishing food",
            "tent", "shelter cold night",
        };
        for (int i = 0; i < pairs.length; i += 2) RELATED_WORDS.put(pairs[i], pairs[i + 1]);
    }

    static final double QUESTION_WEIGHT = 0.7;
    private static final Pattern WORD = Pattern.compile("[a-z0-9]+");

    public static final class Page {
        public String t = "";
        public String s = "";
        public String k = "";
        public String x = "";
        public List<String> q = new ArrayList<>();
    }

    public static final class Hit {
        public final double score;
        public final Page page;
        public final int number;

        Hit(double score, Page page, int number) {
            this.score = score;
            this.page = page;
            this.number = number;
        }
    }

    public static final class Relevance {
        public String level = "none";
        public double coverage = 0.0;
        public Integer page;
    }

    public static List<String> splitWords(String text) {
        List<String> words = new ArrayList<>();
        Matcher m = WORD.matcher(text.toLowerCase());
        while (m.find()) {
            String word = m.group();
            if (!STOP_WORDS.contains(word) && word.length() > 1) words.add(word);
        }
        return words;
    }

    public static String stem(String word) {
        for (String ending : new String[] {"ing", "ers", "ies", "es", "ed", "s"}) {
            if (word.length() > ending.length() + 3 && word.endsWith(ending)) {
                return word.substring(0, word.length() - ending.length());
            }
        }
        return word;
    }

    private static LinkedHashMap<String, Double> count(List<String> words) {
        LinkedHashMap<String, Double> counts = new LinkedHashMap<>();
        for (String word : words) {
            String key = stem(word);
            counts.put(key, Util.get(counts, key, 0.0) + 1);
        }
        return counts;
    }

    public final List<Page> pages;
    private final Map<String, List<int[]>> wordToPages = new HashMap<>();
    private final List<Integer> pageLengths = new ArrayList<>();
    private final double averageLength;
    private final Map<String, List<int[]>> wordToQuestions = new HashMap<>();
    private final List<Integer> questionLengths = new ArrayList<>();
    private final List<Integer> questionOwner = new ArrayList<>();
    private final double averageQuestionLength;
    public final List<Set<String>> pageTopics = new ArrayList<>();
    public final List<Set<String>> pageWho = new ArrayList<>();
    public final List<Set<String>> pageVocab = new ArrayList<>();
    public final List<Boolean> pagePrepare = new ArrayList<>();
    final Safety safety;

    public Guide(List<Page> pages, Safety safety) {
        this.pages = pages;
        this.safety = safety;
        for (Page page : pages) {
            String about = (page.t + ", " + page.k + ", " + Util.join(", ", page.q)).replace("*", "");
            pageTopics.add(new HashSet<>(Situation.topicsIn(safety, about)));
            pageWho.add(new HashSet<>(Situation.whoIn(safety, page.t + ", " + page.k)));
            pagePrepare.add(safety.prepare.matcher(Safety.clean(page.t + " " + Util.join(" ", page.q))).find());
            Set<String> vocab = new HashSet<>();
            for (String w : splitWords(page.t + " " + page.k + " " + Util.join(" ", page.q) + " " + page.x)) vocab.add(stem(w));
            pageVocab.add(vocab);
        }
        long total = 0;
        for (int number = 0; number < pages.size(); number++) {
            Page page = pages.get(number);
            String full = page.t + " " + page.k + page.k + " " + page.x;
            LinkedHashMap<String, Double> counts = count(splitWords(full));
            int length = 0;
            for (Map.Entry<String, Double> e : counts.entrySet()) {
                int times = (int) Math.round(e.getValue());
                List<int[]> list = wordToPages.get(e.getKey());
                if (list == null) { list = new ArrayList<>(); wordToPages.put(e.getKey(), list); }
                list.add(new int[] {number, times});
                length += times;
            }
            pageLengths.add(length);
            total += length;
        }
        averageLength = (double) total / Math.max(1, pages.size());

        long questionTotal = 0;
        for (int number = 0; number < pages.size(); number++) {
            Page page = pages.get(number);
            List<String> keys = new ArrayList<>(page.q);
            for (String phrase : page.k.split(",", -1)) {
                if (!phrase.trim().isEmpty()) keys.add(phrase);
            }
            for (String asked : keys) {
                LinkedHashMap<String, Double> counts = count(splitWords(asked));
                int length = 0;
                for (Map.Entry<String, Double> e : counts.entrySet()) {
                    int times = (int) Math.round(e.getValue());
                    List<int[]> list = wordToQuestions.get(e.getKey());
                if (list == null) { list = new ArrayList<>(); wordToQuestions.put(e.getKey(), list); }
                list.add(new int[] {questionOwner.size(), times});
                    length += times;
                }
                questionLengths.add(length);
                questionTotal += length;
                questionOwner.add(number);
            }
        }
        averageQuestionLength = (double) questionTotal / Math.max(1, questionOwner.size());
    }

    double rarity(String word) {
        List<int[]> matches = wordToPages.get(word);
        int found = matches == null ? 0 : matches.size();
        return Math.log(1 + (pages.size() - found + 0.5) / (found + 0.5));
    }

    public List<Hit> search(String question, int howMany, Situation situation) {
        List<String> questionWords = splitWords(question);
        LinkedHashMap<String, Double> terms = count(questionWords);
        if (situation != null && situation.temperatureF != null) {
            String[] add = situation.temperatureF <= 40 ? new String[] {"cold", "warm", "freezing"}
                : situation.temperatureF >= 90 ? new String[] {"heat", "hot", "cool"} : new String[0];
            for (String word : add) terms.put(stem(word), Util.get(terms, stem(word), 0.0) + 1.0);
        }
        for (String word : questionWords) {
            String related = RELATED_WORDS.get(word);
            if (related == null) continue;
            for (String r : related.split(" ")) {
                String key = stem(r);
                terms.put(key, Util.get(terms, key, 0.0) + 0.5);
            }
        }

        final LinkedHashMap<Integer, Double> scores = new LinkedHashMap<>();
        int count = pages.size();
        for (Map.Entry<String, Double> e : terms.entrySet()) {
            List<int[]> matches = wordToPages.get(e.getKey());
            if (matches == null) continue;
            double weight = e.getValue();
            double rarity = Math.log(1 + (count - matches.size() + 0.5) / (matches.size() + 0.5));
            for (int[] match : matches) {
                double ratio = pageLengths.get(match[0]) / averageLength;
                double add = weight * rarity * match[1] * 2.2 / (match[1] + 1.2 * (0.25 + 0.75 * ratio));
                scores.put(match[0], Util.get(scores, match[0], 0.0) + add);
            }
        }

        LinkedHashMap<Integer, Double> questionScores = new LinkedHashMap<>();
        int questionCount = questionOwner.size();
        for (Map.Entry<String, Double> e : terms.entrySet()) {
            List<int[]> matches = wordToQuestions.get(e.getKey());
            if (matches == null) continue;
            double weight = e.getValue();
            double rarity = Math.log(1 + (questionCount - matches.size() + 0.5) / (matches.size() + 0.5));
            for (int[] match : matches) {
                double ratio = questionLengths.get(match[0]) / averageQuestionLength;
                double add = weight * rarity * match[1] * 2.2 / (match[1] + 1.2 * (0.25 + 0.75 * ratio));
                questionScores.put(match[0], Util.get(questionScores, match[0], 0.0) + add);
            }
        }
        LinkedHashMap<Integer, Double> bestQuestion = new LinkedHashMap<>();
        for (Map.Entry<Integer, Double> e : questionScores.entrySet()) {
            int owner = questionOwner.get(e.getKey());
            bestQuestion.put(owner, Math.max(Util.get(bestQuestion, owner, 0.0), e.getValue()));
        }
        for (Map.Entry<Integer, Double> e : bestQuestion.entrySet()) {
            scores.put(e.getKey(), Util.get(scores, e.getKey(), 0.0) + QUESTION_WEIGHT * e.getValue());
        }
        for (Map.Entry<Integer, Double> e : scores.entrySet()) {
            if ("note".equals(pages.get(e.getKey()).s)) e.setValue(e.getValue() * 1.6);
        }
        if (situation != null) {
            Set<String> wanted = new HashSet<>(situation.mainTopics());
            for (Map.Entry<Integer, Double> e : scores.entrySet()) {
                Set<String> page = pageTopics.get(e.getKey());
                double value = e.getValue();
                if (!wanted.isEmpty()) {
                    int shared = 0;
                    for (String topic : wanted) if (page.contains(topic)) shared++;
                    if (shared > 0) value *= 1 + 0.8 * Math.min(shared, 3);
                    else if (!page.isEmpty()) value *= 0.35;
                }
                if (situation.petPatient != pageWho.get(e.getKey()).contains("pet")) value *= 0.4;
                if (situation.prepare && pagePrepare.get(e.getKey())) value *= 1.2;
                e.setValue(value);
            }
        }

        List<Integer> order = new ArrayList<>(scores.keySet());
        Collections.sort(order, new java.util.Comparator<Integer>() {
            @Override
            public int compare(Integer a, Integer b) {
                return Double.compare(scores.get(b), scores.get(a));
            }
        });
        List<Hit> hits = new ArrayList<>();
        for (int i = 0; i < Math.min(howMany, order.size()); i++) {
            hits.add(new Hit(scores.get(order.get(i)), pages.get(order.get(i)), order.get(i)));
        }
        return hits;
    }

    public Relevance relevance(String question, List<Hit> results, Situation situation) {
        double top = results.isEmpty() ? 0 : results.get(0).score;
        List<Relevance> judged = new ArrayList<>();
        for (int i = 0; i < Math.min(3, results.size()); i++) {
            Hit hit = results.get(i);
            if (hit.score < 0.5 * top) break;
            Relevance r = pageRelevance(question, hit.number, situation);
            r.page = hit.number;
            judged.add(r);
        }
        if (judged.isEmpty()) return new Relevance();
        int best = 0;
        for (Relevance r : judged) best = Math.max(best, levelOrder(r.level));
        for (Relevance r : judged) if (levelOrder(r.level) == best) return r;
        return judged.get(0);
    }

    static int levelOrder(String level) {
        return level.equals("answer") ? 2 : level.equals("related") ? 1 : 0;
    }

    Relevance pageRelevance(String question, int number, Situation situation) {
        Relevance r = new Relevance();
        LinkedHashMap<String, Object[]> weights = new LinkedHashMap<>();
        for (String word : splitWords(question)) {
            if (safety.genericWords.contains(word)) continue;
            weights.put(stem(word), new Object[] {rarity(stem(word)), word});
        }
        Set<String> wanted = new HashSet<>(situation.mainTopics());
        wanted.remove("car");
        Set<String> shared = new HashSet<>();
        for (String topic : wanted) if (pageTopics.get(number).contains(topic)) shared.add(topic);
        if (weights.isEmpty()) {
            r.level = shared.isEmpty() ? "none" : "answer";
            return r;
        }
        Set<String> vocab = pageVocab.get(number);
        Set<String> explained = new HashSet<>();
        for (String topic : shared) {
            List<String> spans = situation.spans.get(topic);
            if (spans == null) continue;
            for (String span : spans) for (String w : splitWords(span)) explained.add(stem(w));
        }
        double total = 0, covered = 0;
        for (Map.Entry<String, Object[]> e : weights.entrySet()) {
            double weight = (Double) e.getValue()[0];
            String word = (String) e.getValue()[1];
            total += weight;
            if (vocab.contains(e.getKey()) || explained.contains(e.getKey())) {
                covered += weight;
            } else {
                String related = RELATED_WORDS.get(word);
                boolean any = false;
                if (related != null) for (String rw : related.split(" ")) if (vocab.contains(stem(rw))) any = true;
                if (any) covered += 0.5 * weight;
            }
        }
        double coverage = covered / total;
        r.coverage = coverage;
        if (!wanted.isEmpty()) {
            if (shared.equals(wanted) && coverage >= safety.relatedCoverage) r.level = "answer";
            else if (!shared.isEmpty() && coverage >= safety.answerCoverage) r.level = "answer";
            else if (!shared.isEmpty() || coverage >= safety.answerCoverage) r.level = "related";
            else r.level = "none";
            return r;
        }
        if (coverage >= safety.noTopicAnswer && weights.size() >= 2) r.level = "answer";
        else if (coverage >= safety.noTopicRelated) r.level = "related";
        else r.level = "none";
        return r;
    }

    static List<String> whitespaceWords(String text) {
        List<String> words = new ArrayList<>();
        for (String w : text.trim().split("\\s+")) if (!w.isEmpty()) words.add(w);
        return words;
    }

    public List<String[]> buildNotes(List<Hit> results, Situation situation) {
        List<String[]> picked = new ArrayList<>();
        int used = 0;
        double best = results.isEmpty() ? 0 : results.get(0).score;
        Set<String> wanted = situation == null ? new HashSet<String>() : new HashSet<>(situation.mainTopics());
        Set<String> covered = new HashSet<>();
        for (int i = 0; i < Math.min(6, results.size()); i++) {
            if (picked.size() >= 3) break;
            Hit hit = results.get(i);
            Set<String> topics = pageTopics.get(hit.number);
            Set<String> fresh = new HashSet<>();
            for (String topic : wanted) if (topics.contains(topic) && !covered.contains(topic)) fresh.add(topic);
            if (!picked.isEmpty() && hit.score < 0.75 * best && !(!fresh.isEmpty() && hit.score >= 0.4 * best)) continue;
            if (picked.isEmpty() || hit.score >= 0.75 * best || !fresh.isEmpty()) {
                List<String> words = whitespaceWords(hit.page.x);
                String text = Util.join(" ", words.subList(0, Math.min(200, words.size())));
                int textWords = whitespaceWords(text).size();
                if (!picked.isEmpty() && used + textWords > 320) continue;
                picked.add(new String[] {"[" + hit.page.t + "]\n" + text, "[" + hit.page.t + "]\n" + hit.page.x});
                used += textWords;
                covered.addAll(topics);
            }
        }
        return picked;
    }

    public static List<Hit> sameSubjectFirst(List<Hit> results, String cardTitle) {
        Set<String> subject = new HashSet<>();
        for (String w : splitWords(cardTitle)) subject.add(stem(w));
        double best = results.isEmpty() ? 0 : results.get(0).score;
        for (int number = 0; number < results.size(); number++) {
            Hit hit = results.get(number);
            if (hit.score < 0.75 * best) break;
            String about = hit.page.t + " " + Util.join(" ", hit.page.q) + " " + hit.page.k;
            for (String w : splitWords(about)) {
                if (subject.contains(stem(w))) {
                    List<Hit> moved = new ArrayList<>();
                    moved.add(hit);
                    moved.addAll(results.subList(0, number));
                    moved.addAll(results.subList(number + 1, results.size()));
                    return moved;
                }
            }
        }
        return results;
    }

    public static final class Turn {
        public String q = "";
        public String a = "";
        public String card;
    }

    public static final int CONTEXT_TOKENS = 2048;
    public static final int ANSWER_TOKENS = 320;
    public static final int PROMPT_ROOM = CONTEXT_TOKENS - ANSWER_TOKENS - 16;

    public static int estimateTokens(String text) {
        return text.getBytes(java.nio.charset.StandardCharsets.UTF_8).length * 10 / 28 + 4;
    }

    public static final class Budget {
        public int room = PROMPT_ROOM;
        public int required;
        public int pagesKept, pagesDropped, turnsKept, turnsDropped;
        public int estimated;
        public boolean tooLong;
        public List<Integer> kept = new ArrayList<>();
    }

    public static List<String[]> buildMessages(String question, List<String> pages, List<Turn> history, String cardNotes,
                                               String mathNote, String onScreen, Budget budget) {
        List<String> required = new ArrayList<>();
        if (cardNotes != null && !cardNotes.isEmpty()) required.add(cardNotes);
        if (mathNote != null && !mathNote.isEmpty()) required.add(mathNote);
        String ending = "";
        if (onScreen != null) ending += "\n\nAlready on screen: " + onScreen;
        ending += "\n\nQuestion: " + question;
        int used = estimateTokens(SYSTEM_PROMPT) + estimateTokens("Guide notes:\n" + Util.join("\n\n", required) + ending) + 8;
        budget.required = used;
        if (used > PROMPT_ROOM) {
            budget.tooLong = true;
            return null;
        }
        List<String> notes = new ArrayList<>(required);
        for (int number = 0; number < pages.size(); number++) {
            String page = pages.get(number);
            int cost = estimateTokens(page) + 2;
            if (used + cost <= PROMPT_ROOM) {
                notes.add(page);
                used += cost;
                budget.pagesKept++;
                budget.kept.add(number);
            } else {
                budget.pagesDropped++;
            }
        }
        List<String[]> turns = new ArrayList<>();
        int from = Math.max(0, history.size() - 3);
        List<Turn> recent = history.subList(from, history.size());
        for (int i = recent.size() - 1; i >= 0; i--) {
            Turn turn = recent.get(i);
            List<String> words = whitespaceWords(turn.a == null ? "" : turn.a);
            String answer = Util.join(" ", words.subList(0, Math.min(80, words.size())));
            if (answer.isEmpty()) answer = "OK.";
            String asked = turn.q == null ? "" : turn.q;
            if (asked.length() > 300) asked = asked.substring(0, 300);
            int cost = estimateTokens(asked) + estimateTokens(answer) + 10;
            if (used + cost <= PROMPT_ROOM) {
                turns.add(0, new String[] {asked, answer});
                used += cost;
                budget.turnsKept++;
            } else {
                budget.turnsDropped++;
            }
        }
        List<String[]> messages = new ArrayList<>();
        messages.add(new String[] {"system", SYSTEM_PROMPT});
        for (String[] turn : turns) {
            messages.add(new String[] {"user", turn[0]});
            messages.add(new String[] {"assistant", turn[1]});
        }
        messages.add(new String[] {"user", "Guide notes:\n" + Util.join("\n\n", notes) + ending});
        budget.estimated = used;
        return messages;
    }

    @SuppressWarnings("unchecked")
    public static List<Page> readPages(String json) {
        List<Page> pages = new ArrayList<>();
        for (Object item : (List<Object>) Json.parse(json)) {
            Map<String, Object> map = (Map<String, Object>) item;
            Page page = new Page();
            page.t = String.valueOf(Util.get(map, "t", ""));
            page.s = String.valueOf(Util.get(map, "s", ""));
            Object k = map.get("k");
            page.k = k == null ? "" : String.valueOf(k);
            page.x = String.valueOf(Util.get(map, "x", ""));
            Object q = map.get("q");
            if (q instanceof List) for (Object one : (List<Object>) q) page.q.add(String.valueOf(one));
            pages.add(page);
        }
        return pages;
    }
}
