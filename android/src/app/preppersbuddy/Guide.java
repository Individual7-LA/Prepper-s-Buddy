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
        + "Never give advice that hurts anyone.";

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

        Hit(double score, Page page) {
            this.score = score;
            this.page = page;
        }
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

    public Guide(List<Page> pages) {
        this.pages = pages;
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

    public List<Hit> search(String question, int howMany) {
        List<String> questionWords = splitWords(question);
        LinkedHashMap<String, Double> terms = count(questionWords);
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

        List<Integer> order = new ArrayList<>(scores.keySet());
        Collections.sort(order, new java.util.Comparator<Integer>() {
            @Override
            public int compare(Integer a, Integer b) {
                return Double.compare(scores.get(b), scores.get(a));
            }
        });
        List<Hit> hits = new ArrayList<>();
        for (int i = 0; i < Math.min(howMany, order.size()); i++) {
            hits.add(new Hit(scores.get(order.get(i)), pages.get(order.get(i))));
        }
        return hits;
    }

    static List<String> whitespaceWords(String text) {
        List<String> words = new ArrayList<>();
        for (String w : text.trim().split("\\s+")) if (!w.isEmpty()) words.add(w);
        return words;
    }

    public static List<String> buildNotes(List<Hit> results) {
        List<String> notes = new ArrayList<>();
        int used = 0;
        double best = results.isEmpty() ? 0 : results.get(0).score;
        for (int i = 0; i < Math.min(3, results.size()); i++) {
            Hit hit = results.get(i);
            if (hit.score < 0.75 * best) continue;
            List<String> words = whitespaceWords(hit.page.x);
            String text = Util.join(" ", words.subList(0, Math.min(200, words.size())));
            int textWords = whitespaceWords(text).size();
            if (!notes.isEmpty() && used + textWords > 320) break;
            notes.add("[" + hit.page.t + "]\n" + text);
            used += textWords;
        }
        return notes;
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

    public static List<String[]> buildMessages(String question, List<Hit> results, List<Turn> history, String cardText, String onScreen) {
        List<String[]> messages = new ArrayList<>();
        messages.add(new String[] {"system", SYSTEM_PROMPT});
        int from = Math.max(0, history.size() - 3);
        for (Turn turn : history.subList(from, history.size())) {
            List<String> words = whitespaceWords(turn.a == null ? "" : turn.a);
            String answer = Util.join(" ", words.subList(0, Math.min(80, words.size())));
            String q = turn.q == null ? "" : turn.q;
            messages.add(new String[] {"user", q.length() > 300 ? q.substring(0, 300) : q});
            messages.add(new String[] {"assistant", answer.isEmpty() ? "OK." : answer});
        }
        List<String> notes;
        if (cardText != null) {
            String cardTitle = cardText.split("\n", -1)[0].replaceAll("^[\\[\\]]+", "").replaceAll("[\\[\\]]+$", "");
            List<Hit> others = new ArrayList<>();
            for (Hit hit : results) if (!hit.page.t.equals(cardTitle)) others.add(hit);
            notes = new ArrayList<>();
            notes.add(cardText);
            List<String> extra = buildNotes(sameSubjectFirst(others, cardTitle));
            if (!extra.isEmpty()) notes.add(extra.get(0));
        } else {
            notes = buildNotes(results);
        }
        String message = "Guide notes:\n" + Util.join("\n\n", notes);
        if (onScreen != null) message += "\n\nAlready on screen: " + onScreen;
        message += "\n\nQuestion: " + question;
        messages.add(new String[] {"user", message});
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
