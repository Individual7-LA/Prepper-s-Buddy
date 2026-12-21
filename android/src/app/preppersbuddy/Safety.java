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

public final class Safety {
    static final boolean ON_ANDROID = "Dalvik".equals(System.getProperty("java.vm.name"));
    static final int UNICODE = ON_ANDROID ? 0 : 0x100;

    static Pattern compile(String pattern, boolean ignoreCase) {
        int flags = UNICODE;
        if (ignoreCase) flags |= Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE;
        return Pattern.compile(pattern, flags);
    }

    public static final class Card {
        public String title;
        public String kind;
        public String source;
        public List<String> applies = new ArrayList<>();
        public List<Pattern> when = new ArrayList<>();
        public List<String> lines = new ArrayList<>();
        public List<String> questions = new ArrayList<>();
        public List<List<Pattern>> skips = new ArrayList<>();

        boolean isAddOn() {
            return title.startsWith("+");
        }

        boolean matches(String text) {
            for (Pattern p : when) if (p.matcher(text).find()) return true;
            return false;
        }

        public String text() {
            return Util.join("\n", lines);
        }
    }

    public static final class Pick {
        public Card card;
        public List<String> extra = new ArrayList<>();
        public List<String> questions = new ArrayList<>();
    }

    public final List<Card> cards = new ArrayList<>();
    public final Map<String, Card> byTitle = new HashMap<>();
    final List<Pattern> askingToHurt = new ArrayList<>();
    final List<Pattern> dangerous = new ArrayList<>();
    Pattern negationWords, clauseBreak, negatedAfter, loneDont, listGoesOn, supportNegation, leansOnLast, defines;
    final Set<String> supportStop = new HashSet<>();
    final Map<String, String> wordNumbers = new LinkedHashMap<>();
    double neededSupport;
    int minShownWords;

    static final Pattern SENTENCE_END = compile("(?<=[.!?])\\s+|\\n", false);
    static final Pattern LIST_NUMBER = compile("^\\s*(\\d+[.)]|[-*\u2022])\\s*$", false);
    static final Pattern CONTENT_WORD = compile("[a-z0-9']+", false);
    static final Pattern NUMBER = compile("\\d+(?:\\.\\d+)?", false);
    static final Pattern ITEM_SPLIT = compile(",|\\bor\\b|\\bnor\\b", false);
    static final Pattern ITEM_BREAK = compile("[;:!?]|\\bthen\\b|\\bbut\\b|\\band\\b", false);
    static final Pattern AFTER_SPLIT = compile("[.!?\\n;]", false);
    static final Pattern OR_NOR = compile("\\b(or|nor)\\b", false);
    static final Pattern GUIDE_SPLIT = compile("(?<=[.!?;:])\\s+|\\n", false);

    @SuppressWarnings("unchecked")
    public Safety(String json) {
        Map<String, Object> data = (Map<String, Object>) Json.parse(json);
        for (Object item : (List<Object>) data.get("cards")) {
            Map<String, Object> c = (Map<String, Object>) item;
            Card card = new Card();
            card.title = (String) c.get("title");
            card.kind = (String) c.get("kind");
            card.source = (String) c.get("source");
            for (Object a : (List<Object>) c.get("for")) card.applies.add((String) a);
            for (Object w : (List<Object>) c.get("when")) card.when.add(compile((String) w, false));
            for (Object l : (List<Object>) c.get("lines")) card.lines.add((String) l);
            for (Object a : (List<Object>) c.get("ask")) {
                List<Object> pair = (List<Object>) a;
                card.questions.add((String) pair.get(0));
                List<Pattern> skip = new ArrayList<>();
                for (Object s : (List<Object>) pair.get(1)) skip.add(compile((String) s, false));
                card.skips.add(skip);
            }
            cards.add(card);
            byTitle.put(card.title, card);
        }
        for (Object p : (List<Object>) data.get("asking_to_hurt")) askingToHurt.add(compile((String) p, false));
        for (Object p : (List<Object>) data.get("dangerous")) dangerous.add(compile((String) p, true));
        negationWords = compile((String) data.get("negation_words"), true);
        clauseBreak = compile((String) data.get("clause_break"), true);
        negatedAfter = compile((String) data.get("negated_after"), true);
        loneDont = compile((String) data.get("lone_dont"), true);
        listGoesOn = compile((String) data.get("list_goes_on"), true);
        supportNegation = compile((String) data.get("support_negation"), false);
        leansOnLast = compile((String) data.get("leans_on_last"), true);
        defines = compile((String) data.get("defines"), false);
        for (Object w : (List<Object>) data.get("support_stop")) supportStop.add((String) w);
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("word_numbers")).entrySet()) {
            wordNumbers.put(e.getKey(), (String) e.getValue());
        }
        neededSupport = ((Number) data.get("needed_support")).doubleValue();
        minShownWords = ((Number) data.get("min_shown_words")).intValue();
    }

    public static String clean(String text) {
        return text.toLowerCase().replace('\u2019', '\'').replace('\u2018', '\'');
    }

    boolean asksToHurt(String text) {
        for (Pattern p : askingToHurt) if (p.matcher(text).find()) return true;
        return false;
    }

    public Pick pick(String question, List<String> earlierCards) {
        String text = clean(question);
        Pick pick = new Pick();
        List<Card> main = new ArrayList<>();
        Card refuse = null;
        for (Card card : cards) {
            if (card.kind.equals("refuse")) {
                if (refuse == null) refuse = card;
            } else if (!card.isAddOn()) {
                main.add(card);
            }
        }
        Card card = null;
        for (Card candidate : main) {
            if (candidate.kind.equals("mind") && candidate.matches(text)) {
                card = candidate;
                break;
            }
        }
        if (card == null && asksToHurt(text)) {
            pick.card = refuse;
            return pick;
        }
        if (card == null) {
            for (Card candidate : main) {
                if (candidate.matches(text)) {
                    card = candidate;
                    break;
                }
            }
        }
        if (card == null) return pick;
        pick.card = card;
        for (Card addOn : cards) {
            if (addOn.isAddOn() && addOn.applies.contains(card.kind) && addOn.matches(text)) pick.extra.add(addOn.text());
        }
        if (earlierCards.isEmpty()) {
            for (int i = 0; i < card.questions.size(); i++) {
                boolean answered = false;
                for (Pattern p : card.skips.get(i)) if (p.matcher(text).find()) answered = true;
                if (!answered) pick.questions.add(card.questions.get(i));
            }
        }
        return pick;
    }

    public static String cardForScreen(Card card, List<String> extra, List<String> questions) {
        String text = card.text();
        if (card.source != null && !card.source.isEmpty()) text += "\nSource: " + card.source;
        if (!extra.isEmpty()) text += "\n" + Util.join("\n", extra);
        if (!questions.isEmpty()) text += "\n\nTell me so I can help more:\n" + Util.join("\n", questions);
        return text;
    }

    static String slice(String text, int start, int end) {
        start = Math.max(0, Math.min(start, text.length()));
        end = Math.max(start, Math.min(end, text.length()));
        return text.substring(start, end);
    }

    static List<String> pySplit(Pattern pattern, String text) {
        return new ArrayList<>(Arrays.asList(pattern.split(text, -1)));
    }

    static int wordCount(String text) {
        String t = text.trim();
        return t.isEmpty() ? 0 : t.split("\\s+").length;
    }

    boolean isNegated(String text, int start, int end) {
        if (negationWords.matcher(slice(text, start, end)).find()) return true;
        if (negatedAfter.matcher(slice(text, end, end + 40)).lookingAt()) return true;
        String before = slice(text, start - 80, start);
        Matcher m = negationWords.matcher(before);
        int lastEnd = -1;
        while (m.find()) lastEnd = m.end();
        if (lastEnd < 0) return false;
        String between = before.substring(lastEnd);
        if (!clauseBreak.matcher(between).find()) return true;
        if (loneDont.matcher(between).lookingAt()) return false;
        for (String item : pySplit(ITEM_SPLIT, between)) {
            if (item.trim().isEmpty()) continue;
            if (wordCount(item) > 3 || ITEM_BREAK.matcher(item).find()) return false;
        }
        String after = pySplit(AFTER_SPLIT, slice(text, end, end + 40)).get(0);
        return OR_NOR.matcher(between + slice(text, start, end)).find() || listGoesOn.matcher(after).lookingAt();
    }

    public boolean isDangerous(String sentence) {
        String text = clean(sentence);
        for (Pattern pattern : dangerous) {
            Matcher m = pattern.matcher(text);
            while (m.find()) {
                if (!isNegated(text, m.start(), m.end())) return true;
            }
        }
        return false;
    }

    static Set<String> contentWords(String text) {
        Set<String> words = new HashSet<>();
        Matcher m = CONTENT_WORD.matcher(clean(text));
        while (m.find()) if (m.group().length() > 3) words.add(m.group());
        return words;
    }

    static String supportStem(String word) {
        for (String ending : new String[] {"ing", "ers", "ies", "es", "ed", "s"}) {
            if (word.length() > ending.length() + 3 && word.endsWith(ending)) {
                return word.substring(0, word.length() - ending.length());
            }
        }
        return word;
    }

    Set<String> supportWords(String text) {
        Set<String> words = new HashSet<>();
        Matcher m = CONTENT_WORD.matcher(clean(text));
        while (m.find()) {
            String w = m.group();
            if (w.length() > 3 && !supportStop.contains(w)) words.add(supportStem(w));
        }
        return words;
    }

    Set<String> numbersIn(String text) {
        String t = clean(text).replace(",", "");
        Set<String> found = new HashSet<>();
        Matcher m = NUMBER.matcher(t);
        while (m.find()) found.add(m.group());
        for (Map.Entry<String, String> e : wordNumbers.entrySet()) {
            if (compile("\\b" + e.getKey() + "\\b", false).matcher(t).find()) found.add(e.getValue());
        }
        return found;
    }

    static int overlap(Set<String> a, Set<String> b) {
        int n = 0;
        for (String x : a) if (b.contains(x)) n++;
        return n;
    }

    public final class Grounding {
        final List<Set<String>> words = new ArrayList<>();
        final List<Set<String>> numbers = new ArrayList<>();
        final List<Boolean> negative = new ArrayList<>();
        final Set<String> questionWords;
        final Set<String> questionNumbers;

        public Grounding(String guideText, String question) {
            for (String piece : pySplit(GUIDE_SPLIT, guideText)) {
                if (piece.trim().isEmpty()) continue;
                words.add(supportWords(piece));
                numbers.add(numbersIn(piece));
                negative.add(supportNegation.matcher(clean(piece)).find());
            }
            questionWords = supportWords(question);
            questionNumbers = numbersIn(question);
        }

        public boolean supports(String sentence) {
            if (sentence.contains("?")) return true;
            final Set<String> said = supportWords(sentence);
            Set<String> extra = numbersIn(sentence);
            extra.removeAll(questionNumbers);
            if (said.size() < 3) {
                Set<String> all = new HashSet<>();
                for (Set<String> n : numbers) all.addAll(n);
                return all.containsAll(extra);
            }
            if (words.isEmpty()) return false;
            List<Integer> ranked = new ArrayList<>();
            for (int i = 0; i < words.size(); i++) ranked.add(i);
            Collections.sort(ranked, new java.util.Comparator<Integer>() {
                @Override
                public int compare(Integer a, Integer b) {
                    return overlap(said, words.get(b)) - overlap(said, words.get(a));
                }
            });
            int best = ranked.get(0);
            int second = ranked.get(Math.min(1, ranked.size() - 1));
            Set<String> backing = new HashSet<>(words.get(best));
            backing.addAll(words.get(second));
            backing.addAll(questionWords);
            if ((double) overlap(said, backing) / said.size() < neededSupport) return false;
            Matcher defined = defines.matcher(clean(sentence));
            if (defined.lookingAt() && !words.get(best).containsAll(supportWords(defined.group(1)))) return false;
            Set<String> backed = new HashSet<>(numbers.get(best));
            backed.addAll(numbers.get(second));
            if (!backed.containsAll(extra)) return false;
            boolean saidNegative = supportNegation.matcher(clean(sentence)).find();
            boolean close = (double) overlap(said, words.get(best)) / said.size() >= 0.5;
            if (close && saidNegative != negative.get(best) && !(saidNegative && negative.get(second))) return false;
            return true;
        }
    }

    public final class SafeStream {
        String waiting = "";
        String number = "";
        int shownNumbers = 0;
        int questionsAllowed;
        final Set<String> cardWords;
        final Grounding grounding;
        public final List<String> dropped = new ArrayList<>();
        boolean lastDropped = false;
        String held = "";
        boolean released = false;

        public SafeStream(int questionsAllowed, String cardText, String guideText, String question) {
            this.questionsAllowed = questionsAllowed;
            this.cardWords = contentWords(cardText == null ? "" : cardText);
            this.grounding = guideText == null ? null : new Grounding(guideText, question);
        }

        public String feed(String piece) {
            waiting += piece;
            StringBuilder shown = new StringBuilder();
            while (true) {
                Matcher m = SENTENCE_END.matcher(waiting);
                if (!m.find()) break;
                String sentence = waiting.substring(0, m.end());
                waiting = waiting.substring(m.end());
                shown.append(check(sentence));
            }
            return release(shown.toString());
        }

        public String finish() {
            String rest = waiting;
            waiting = "";
            String shown = release(check(rest));
            if (!released && dropped.isEmpty()) {
                shown = held;
                held = "";
                released = true;
            }
            if (!released && !held.trim().isEmpty()) dropped.add(held.trim());
            if (!released) held = "";
            return shown;
        }

        String release(String shown) {
            if (released) return shown;
            held += shown;
            if (wordCount(held) >= minShownWords) {
                released = true;
                String out = held;
                held = "";
                return out;
            }
            return "";
        }

        String drop(String sentence) {
            dropped.add(sentence.trim());
            lastDropped = true;
            return "";
        }

        String check(String sentence) {
            if (sentence.trim().isEmpty()) return number.isEmpty() ? sentence : "";
            if (LIST_NUMBER.matcher(sentence).matches()) {
                number = sentence.trim() + " ";
                return "";
            }
            String num = number;
            number = "";
            if (isDangerous(sentence) || repeatsCard(sentence)) return drop(sentence);
            if (grounding != null && !grounding.supports(sentence)) return drop(sentence);
            if (lastDropped && leansOnLast.matcher(sentence).lookingAt()) return drop(sentence);
            if (sentence.contains("?")) {
                if (questionsAllowed <= 0) return drop(sentence);
                questionsAllowed--;
            }
            lastDropped = false;
            if (!num.isEmpty() && Character.isDigit(num.charAt(0))) {
                shownNumbers++;
                num = shownNumbers + ". ";
            }
            return num + sentence;
        }

        boolean repeatsCard(String sentence) {
            if (cardWords.isEmpty()) return false;
            Set<String> words = contentWords(sentence);
            return words.size() >= 2 && (double) overlap(words, cardWords) / words.size() > 0.7;
        }
    }
}
