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
        public List<Boolean> negated = new ArrayList<>();
        public String who = "";
        public List<String> topics = new ArrayList<>();
        public List<Pattern> maybe = new ArrayList<>();
        public List<Boolean> maybeNegated = new ArrayList<>();
        public String check = "";
        public String redirect = "";
        public List<List<String>> onlyFor = new ArrayList<>();
        public List<List<String>> notFor = new ArrayList<>();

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

        public List<String> shownLines(List<String> who) {
            List<String> kept = new ArrayList<>();
            for (int i = 0; i < lines.size(); i++) {
                List<String> only = i < onlyFor.size() ? onlyFor.get(i) : new ArrayList<String>();
                List<String> never = i < notFor.size() ? notFor.get(i) : new ArrayList<String>();
                if (!only.isEmpty() && !anyIn(only, who)) continue;
                if (!never.isEmpty() && anyIn(never, who)) continue;
                kept.add(lines.get(i));
            }
            return renumber(kept);
        }

        public List<String> hiddenLines(List<String> who) {
            Set<String> shown = new HashSet<>();
            for (String line : shownLines(who)) shown.add(STEP_START.matcher(line).replaceFirst(""));
            List<String> hidden = new ArrayList<>();
            for (String line : lines) {
                String bare = STEP_START.matcher(line).replaceFirst("");
                if (!shown.contains(bare)) hidden.add(bare);
            }
            return hidden;
        }

        public String textFor(List<String> who) {
            return Util.join("\n", shownLines(who));
        }
    }

    static final Pattern STEP_START = compile("^\\d+\\.\\s*", false);

    static boolean anyIn(List<String> names, List<String> who) {
        for (String name : names) if (who.contains(name)) return true;
        return false;
    }

    static List<String> renumber(List<String> lines) {
        List<String> out = new ArrayList<>();
        int number = 0;
        for (String line : lines) {
            Matcher m = STEP_START.matcher(line);
            if (m.lookingAt()) {
                number++;
                line = number + ". " + line.substring(m.end());
            }
            out.add(line);
        }
        return out;
    }

    public static final class Possible {
        public List<Card> cards = new ArrayList<>();
        public boolean danger;
    }

    public static final class Pick {
        public List<Card> cards = new ArrayList<>();
        public List<String> extra = new ArrayList<>();
        public List<String> questions = new ArrayList<>();
    }

    public final List<Card> cards = new ArrayList<>();
    public final Map<String, Card> byTitle = new HashMap<>();
    final List<Pattern> askingToHurt = new ArrayList<>();
    final List<Pattern> dangerous = new ArrayList<>();
    Pattern negationWords, clauseBreak, negatedAfter, loneDont, listGoesOn, supportNegation, defines, denialBefore, clauseEnd, leadIn, clauseSplit;
    public final List<String> topicNames = new ArrayList<>();
    public final List<Pattern> topicPatterns = new ArrayList<>();
    public final Map<String, Pattern> ignoreFor = new HashMap<>();
    public final List<String> whoNames = new ArrayList<>();
    public final List<Pattern> whoPatterns = new ArrayList<>();
    public final List<Pattern> petPatient = new ArrayList<>();
    public Pattern prepare, happening, personHurtByPet, temperature, notWeatherTemp, followUpStart, pointsBack, answerStart;
    public final Set<String> genericWords = new HashSet<>();
    final List<Pattern> danger = new ArrayList<>();
    final List<Boolean> dangerNegated = new ArrayList<>();
    final List<Pattern> spellingWrong = new ArrayList<>();
    final List<String> spellingRight = new ArrayList<>();
    Pattern person, baby, justAsking, medicalAdvice, yesReply, unsureReply, noReply;
    public final Map<String, String[]> redirects = new HashMap<>();
    public double answerCoverage, relatedCoverage, noTopicAnswer, noTopicRelated;
    public final Map<String, String> texts = new HashMap<>();
    int minAnswerWords;
    final Set<String> supportStop = new HashSet<>();
    final Map<String, String> wordNumbers = new LinkedHashMap<>();
    double neededSupport;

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
            for (Object n : (List<Object>) c.get("negated")) card.negated.add((Boolean) n);
            card.who = (String) c.get("who");
            for (Object t : (List<Object>) c.get("topics")) card.topics.add((String) t);
            for (Object w : (List<Object>) c.get("maybe")) card.maybe.add(compile((String) w, false));
            for (Object n : (List<Object>) c.get("maybe_negated")) card.maybeNegated.add((Boolean) n);
            card.check = (String) c.get("check");
            card.redirect = (String) c.get("redirect");
            for (Object o : (List<Object>) c.get("only_for")) {
                List<String> names = new ArrayList<>();
                for (Object n : (List<Object>) o) names.add((String) n);
                card.onlyFor.add(names);
            }
            for (Object o : (List<Object>) c.get("not_for")) {
                List<String> names = new ArrayList<>();
                for (Object n : (List<Object>) o) names.add((String) n);
                card.notFor.add(names);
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
        defines = compile((String) data.get("defines"), false);
        denialBefore = compile((String) data.get("denial_before"), false);
        clauseEnd = compile((String) data.get("clause_end"), false);
        leadIn = compile((String) data.get("lead_in"), true);
        clauseSplit = compile((String) data.get("clause_split"), false);
        minAnswerWords = ((Number) data.get("min_answer_words")).intValue();
        for (Object item : (List<Object>) data.get("topics")) {
            List<Object> pair = (List<Object>) item;
            topicNames.add((String) pair.get(0));
            topicPatterns.add(compile((String) pair.get(1), false));
        }
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("ignore_for")).entrySet()) {
            ignoreFor.put(e.getKey(), compile((String) e.getValue(), false));
        }
        for (Object item : (List<Object>) data.get("who")) {
            List<Object> pair = (List<Object>) item;
            whoNames.add((String) pair.get(0));
            whoPatterns.add(compile((String) pair.get(1), false));
        }
        for (Object p : (List<Object>) data.get("pet_patient")) petPatient.add(compile((String) p, false));
        prepare = compile((String) data.get("prepare"), false);
        happening = compile((String) data.get("happening"), false);
        personHurtByPet = compile((String) data.get("person_hurt_by_pet"), false);
        temperature = compile((String) data.get("temperature"), false);
        notWeatherTemp = compile((String) data.get("not_weather_temp"), false);
        followUpStart = compile((String) data.get("follow_up_start"), false);
        pointsBack = compile((String) data.get("points_back"), false);
        answerStart = compile((String) data.get("answer_start"), false);
        for (Object w : (List<Object>) data.get("generic_words")) genericWords.add((String) w);
        answerCoverage = ((Number) data.get("answer_coverage")).doubleValue();
        relatedCoverage = ((Number) data.get("related_coverage")).doubleValue();
        noTopicAnswer = ((Number) data.get("no_topic_answer")).doubleValue();
        noTopicRelated = ((Number) data.get("no_topic_related")).doubleValue();
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("texts")).entrySet()) texts.put(e.getKey(), (String) e.getValue());
        for (Object w : (List<Object>) data.get("support_stop")) supportStop.add((String) w);
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("word_numbers")).entrySet()) {
            wordNumbers.put(e.getKey(), (String) e.getValue());
        }
        neededSupport = ((Number) data.get("needed_support")).doubleValue();
        for (Object p : (List<Object>) data.get("danger")) danger.add(compile((String) p, false));
        for (Object n : (List<Object>) data.get("danger_negated")) dangerNegated.add((Boolean) n);
        for (Object item : (List<Object>) data.get("spelling")) {
            List<Object> pair = (List<Object>) item;
            spellingWrong.add(compile((String) pair.get(0), false));
            spellingRight.add((String) pair.get(1));
        }
        person = compile((String) data.get("person"), false);
        baby = compile((String) data.get("baby"), false);
        justAsking = compile((String) data.get("just_asking"), false);
        medicalAdvice = compile((String) data.get("medical_advice"), true);
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("redirects")).entrySet()) {
            Map<String, Object> group = (Map<String, Object>) e.getValue();
            redirects.put(e.getKey(), new String[] {(String) group.get("title"), (String) group.get("text")});
        }
        yesReply = compile((String) data.get("yes_reply"), false);
        unsureReply = compile((String) data.get("unsure_reply"), false);
        noReply = compile((String) data.get("no_reply"), false);
    }

    public String normalize(String question) {
        String text = clean(question);
        for (int i = 0; i < spellingWrong.size(); i++) {
            text = spellingWrong.get(i).matcher(text).replaceAll(Matcher.quoteReplacement(spellingRight.get(i)));
        }
        return text;
    }

    public String replyKind(String question) {
        String text = clean(question).trim();
        if (wordCount(text) > 6) return null;
        if (unsureReply.matcher(text).find()) return "unsure";
        if (noReply.matcher(text).find()) return "no";
        if (yesReply.matcher(text).find()) return "yes";
        return null;
    }

    public Possible possible(String question, Situation situation) {
        String text = normalize(question);
        Set<String> wanted = new HashSet<>(situation.mainTopics());
        boolean isDanger = countHits(danger, dangerNegated, text) > 0;
        List<Card> main = new ArrayList<>();
        for (Card card : cards) if (!card.kind.equals("refuse") && !card.isAddOn()) main.add(card);
        final List<Object[]> matched = new ArrayList<>();
        for (int order = 0; order < main.size(); order++) {
            Card candidate = main.get(order);
            if ((candidate.check == null || candidate.check.isEmpty()) && (candidate.redirect == null || candidate.redirect.isEmpty())) continue;
            int hits = countHits(candidate.maybe, candidate.maybeNegated, text);
            if (hits == 0) continue;
            int shared = 0;
            for (String topic : new HashSet<>(candidate.topics)) if (wanted.contains(topic)) shared++;
            matched.add(new Object[] {hits + 1.5 * shared, order, candidate, hits});
        }
        Collections.sort(matched, new java.util.Comparator<Object[]>() {
            @Override
            public int compare(Object[] a, Object[] b) {
                int c = Double.compare((Double) b[0], (Double) a[0]);
                return c != 0 ? c : Integer.compare((Integer) a[1], (Integer) b[1]);
            }
        });
        boolean anyPet = situation.petPatient;
        for (Object[] item : matched) if ("pet".equals(((Card) item[2]).who)) anyPet = true;
        List<Object[]> kept = new ArrayList<>();
        for (Object[] item : matched) {
            Card card = (Card) item[2];
            if (anyPet ? ("pet".equals(card.who) || !card.kind.equals("medical")) : !"pet".equals(card.who)) kept.add(item);
        }
        int enough = person.matcher(text).find() ? 1 : 2;
        if (!isDanger && (situation.prepare || kept.isEmpty() || (Integer) kept.get(0)[3] < enough)) return null;
        Possible result = new Possible();
        result.danger = isDanger;
        for (int i = 0; i < Math.min(3, kept.size()); i++) result.cards.add((Card) kept.get(i)[2]);
        if (result.cards.isEmpty()) result.cards.add(byTitle.get("Not breathing (CPR)"));
        return result;
    }

    public static String clean(String text) {
        return text.toLowerCase().replace('\u2019', '\'').replace('\u2018', '\'');
    }

    boolean asksToHurt(String text) {
        for (Pattern p : askingToHurt) if (p.matcher(text).find()) return true;
        return false;
    }

    static final Pattern LETTER_WORD = compile("[a-z']+", false);

    boolean triggerNegated(String text, int start) {
        String before = slice(text, start - 60, start);
        List<String> pieces = pySplit(clauseEnd, before);
        String clause = pieces.isEmpty() ? before : pieces.get(pieces.size() - 1);
        List<String> words = new ArrayList<>();
        Matcher m = LETTER_WORD.matcher(clause);
        while (m.find()) words.add(m.group());
        for (String word : words.subList(Math.max(0, words.size() - 3), words.size())) {
            if (denialBefore.matcher(word).matches()) return true;
        }
        return false;
    }

    int strength(Card card, String text) {
        return countHits(card.when, card.negated, text);
    }

    int countHits(List<Pattern> patterns, List<Boolean> negated, String text) {
        int hits = 0;
        for (int i = 0; i < patterns.size(); i++) {
            Matcher m = patterns.get(i).matcher(text);
            boolean hasNegation = i < negated.size() && negated.get(i);
            while (m.find()) {
                if (hasNegation || !triggerNegated(text, m.start())) {
                    hits++;
                    break;
                }
            }
        }
        return hits;
    }

    public Pick pick(String question, List<String> earlierCards, Situation situation) {
        String text = normalize(question);
        Pick pick = new Pick();
        Set<String> wanted = new HashSet<>(situation.mainTopics());
        List<Card> main = new ArrayList<>();
        Card refuse = null;
        for (Card card : cards) {
            if (card.kind.equals("refuse")) {
                if (refuse == null) refuse = card;
            } else if (!card.isAddOn()) {
                main.add(card);
            }
        }
        final List<Object[]> matched = new ArrayList<>();
        for (int order = 0; order < main.size(); order++) {
            Card candidate = main.get(order);
            int hits = strength(candidate, text);
            if (hits == 0) continue;
            int shared = 0;
            for (String topic : new HashSet<>(candidate.topics)) if (wanted.contains(topic)) shared++;
            matched.add(new Object[] {hits + 1.5 * shared, order, candidate});
        }
        Collections.sort(matched, new java.util.Comparator<Object[]>() {
            @Override
            public int compare(Object[] a, Object[] b) {
                int c = Double.compare((Double) b[0], (Double) a[0]);
                return c != 0 ? c : Integer.compare((Integer) a[1], (Integer) b[1]);
            }
        });
        boolean anyPet = false;
        for (Object[] item : matched) if ("pet".equals(((Card) item[2]).who)) anyPet = true;
        List<Card> kept = new ArrayList<>();
        for (Object[] item : matched) {
            Card card = (Card) item[2];
            if (anyPet) {
                if ("pet".equals(card.who) || card.kind.equals("mind") || card.kind.equals("threat")) kept.add(card);
            } else if (situation.petPatient) {
                if (!card.kind.equals("medical")) kept.add(card);
            } else if (!"pet".equals(card.who)) {
                kept.add(card);
            }
        }
        Card mind = null;
        List<Card> others = new ArrayList<>();
        List<Card> later = new ArrayList<>();
        for (Card card : kept) {
            if (card.kind.equals("mind")) {
                if (mind == null) mind = card;
            } else if (card.kind.equals("medical") || card.kind.equals("threat")) {
                others.add(card);
            } else {
                later.add(card);
            }
        }
        others.addAll(later);
        if (mind == null && asksToHurt(text)) {
            pick.cards.add(refuse);
            return pick;
        }
        if (justAsking.matcher(text).find() && !person.matcher(text).find() && countHits(danger, dangerNegated, text) == 0) others.clear();
        if (!others.isEmpty()) {
            Card first = others.get(0);
            if (first.title.equals("Choking") && baby.matcher(text).find()) first = byTitle.get("Choking baby");
            pick.cards.add(first);
        }
        if (mind != null) pick.cards.add(mind);
        if (pick.cards.isEmpty()) return pick;
        for (Card card : pick.cards) {
            for (Card addOn : cards) {
                if (!addOn.isAddOn()) continue;
                String line = addOn.text();
                if (addOn.applies.contains(card.kind) && addOn.matches(text) && !pick.extra.contains(line)) pick.extra.add(line);
            }
        }
        if (earlierCards.isEmpty()) {
            for (Card card : pick.cards) {
                for (int i = 0; i < card.questions.size(); i++) {
                    boolean answered = false;
                    for (Pattern p : card.skips.get(i)) if (p.matcher(text).find()) answered = true;
                    if (!answered && pick.questions.size() < 2) pick.questions.add(card.questions.get(i));
                }
            }
        }
        return pick;
    }

    public static String cardForScreen(Card card, List<String> extra, List<String> questions, List<String> who) {
        String text = card.textFor(who);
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
        final List<String> texts = new ArrayList<>();
        final Set<String> questionWords;
        final Set<String> questionNumbers;

        public Grounding(String guideText, String question) {
            for (String piece : pySplit(GUIDE_SPLIT, guideText)) {
                if (piece.trim().isEmpty()) continue;
                words.add(supportWords(piece));
                numbers.add(numbersIn(piece));
                negative.add(supportNegation.matcher(clean(piece)).find());
                texts.add(piece);
            }
            questionWords = supportWords(question);
            questionNumbers = numbersIn(question);
        }

        public boolean supports(String sentence) {
            if (sentence.contains("?")) return true;
            List<String> clauses = new ArrayList<>();
            for (String clause : pySplit(clauseSplit, sentence)) if (!clause.trim().isEmpty()) clauses.add(clause);
            if (clauses.size() > 1) {
                for (String clause : clauses) if (!supportsClause(clause)) return false;
                return true;
            }
            return supportsClause(sentence);
        }

        boolean negativeNear(int number, Set<String> said) {
            boolean any = false;
            boolean negativeFound = false;
            for (String part : texts.get(number).split(",", -1)) {
                if (overlap(supportWords(part), said) == 0) continue;
                any = true;
                if (supportNegation.matcher(clean(part)).find()) negativeFound = true;
            }
            return any ? negativeFound : negative.get(number);
        }

        boolean supportsClause(String sentence) {
            final Set<String> said = supportWords(sentence);
            final Set<String> claim = new HashSet<>(said);
            claim.removeAll(questionWords);
            if (words.isEmpty()) return false;
            Set<String> extra = numbersIn(sentence);
            extra.removeAll(questionNumbers);
            if (said.size() < 3) {
                Set<String> all = new HashSet<>();
                for (Set<String> n : numbers) all.addAll(n);
                if (!all.containsAll(extra)) return false;
                if (claim.isEmpty()) return true;
                for (Set<String> source : words) if (source.containsAll(claim)) return true;
                return false;
            }
            List<Integer> ranked = new ArrayList<>();
            for (int i = 0; i < words.size(); i++) ranked.add(i);
            Collections.sort(ranked, new java.util.Comparator<Integer>() {
                @Override
                public int compare(Integer a, Integer b) {
                    int c = overlap(claim, words.get(b)) - overlap(claim, words.get(a));
                    return c != 0 ? c : overlap(said, words.get(b)) - overlap(said, words.get(a));
                }
            });
            int best = ranked.get(0);
            int second = ranked.get(Math.min(1, ranked.size() - 1));
            Set<String> backing = new HashSet<>(words.get(best));
            backing.addAll(words.get(second));
            if (claim.isEmpty()) return false;
            if (claim.size() == 1) {
                if (!backing.containsAll(claim)) return false;
            } else if ((double) overlap(claim, backing) / claim.size() < neededSupport) {
                return false;
            }
            Matcher defined = defines.matcher(clean(sentence));
            if (defined.lookingAt() && !words.get(best).containsAll(supportWords(defined.group(1)))) return false;
            Set<String> backed = new HashSet<>(numbers.get(best));
            backed.addAll(numbers.get(second));
            if (!backed.containsAll(extra)) return false;
            boolean saidNegative = supportNegation.matcher(clean(sentence)).find();
            boolean close = (double) overlap(said, words.get(best)) / said.size() >= 0.5;
            if (close && saidNegative != negativeNear(best, said) && !(saidNegative && negative.get(second))) return false;
            return true;
        }

        public boolean contradicts(String sentence) {
            for (String clause : pySplit(clauseSplit, sentence)) {
                Set<String> said = supportWords(clause);
                if (said.size() < 3 || words.isEmpty()) continue;
                boolean saidNegative = supportNegation.matcher(clean(clause)).find();
                for (int i = 0; i < words.size(); i++) {
                    Set<String> source = words.get(i);
                    int shared = overlap(said, source);
                    if (source.size() >= 3 && shared >= 3 && (double) shared / said.size() >= 0.6 && saidNegative != negativeNear(i, said)) return true;
                }
            }
            return false;
        }
    }

    static final Pattern SENTENCE_PIECES = compile("(?<=[.!?])\\s+|\\n+", false);
    static final Pattern STEP_NUMBER = compile("^\\s*(\\d+[.)]|[-*\u2022])\\s*", false);

    public static final class Checked {
        public boolean ok;
        public String text = "";
        public List<String[]> problems = new ArrayList<>();
        public List<String[]> removed = new ArrayList<>();
    }

    static String pyStrip(String text) {
        return text.trim();
    }

    public final class AnswerCheck {
        final int questionsAllowed;
        final Set<String> cardWords;
        final Grounding card;
        final Grounding grounding;
        final List<Set<String>> hidden = new ArrayList<>();
        final List<Set<String>> shownSteps = new ArrayList<>();

        public AnswerCheck(int questionsAllowed, String cardText, String guideText, String question) {
            this(questionsAllowed, cardText, guideText, question, "", new ArrayList<String>());
        }

        public AnswerCheck(int questionsAllowed, String cardText, String guideText, String question, String approvedText, List<String> hiddenSteps) {
            this.questionsAllowed = questionsAllowed;
            String cardBody = cardText == null ? "" : cardText;
            this.cardWords = contentWords(cardBody);
            String steps = pyStrip(cardBody + "\n" + (approvedText == null ? "" : approvedText));
            this.card = steps.isEmpty() ? null : new Grounding(steps, "");
            this.grounding = new Grounding(guideText == null ? "" : guideText, question == null ? "" : question);
            for (String step : hiddenSteps) {
                Set<String> words = contentWords(step);
                if (!words.isEmpty()) hidden.add(words);
            }
            for (String line : steps.split("\n", -1)) {
                Set<String> words = contentWords(line);
                if (!words.isEmpty()) shownSteps.add(words);
            }
        }

        boolean usesHiddenStep(String sentence) {
            Set<String> words = contentWords(sentence);
            if (words.size() < 3 || hidden.isEmpty()) return false;
            double worst = 0, best = 0;
            for (Set<String> step : hidden) worst = Math.max(worst, (double) overlap(words, step) / words.size());
            for (Set<String> step : shownSteps) best = Math.max(best, (double) overlap(words, step) / words.size());
            return worst > 0.6 && worst > best;
        }

        public Checked check(String answer, boolean cutOff) {
            Checked result = new Checked();
            List<Object[]> kept = new ArrayList<>();
            int questionsLeft = questionsAllowed;
            String pendingNumber = "";
            for (String piece : pySplit(SENTENCE_PIECES, answer.replace("**", ""))) {
                if (piece.trim().isEmpty()) continue;
                if (LIST_NUMBER.matcher(piece).matches()) {
                    pendingNumber = piece.trim();
                    continue;
                }
                Matcher numberMatch = STEP_NUMBER.matcher(piece);
                boolean found = numberMatch.lookingAt();
                boolean isStep = (found && Character.isDigit(numberMatch.group(1).charAt(0)))
                    || (!pendingNumber.isEmpty() && Character.isDigit(pendingNumber.charAt(0)));
                String sentence = found ? piece.substring(numberMatch.end()) : piece;
                sentence = pyStrip(sentence);
                pendingNumber = "";
                if (sentence.isEmpty()) continue;
                if (leadIn.matcher(sentence).matches()) {
                    result.removed.add(new String[] {sentence, "lead-in"});
                    continue;
                }
                if (isDangerous(sentence)) {
                    result.problems.add(new String[] {sentence, "unsafe"});
                    continue;
                }
                if (card != null && card.contradicts(sentence)) {
                    result.problems.add(new String[] {sentence, "goes against the emergency card"});
                    continue;
                }
                if (medicalAdvice.matcher(sentence).find()) {
                    result.problems.add(new String[] {sentence, "medical advice"});
                    continue;
                }
                if (usesHiddenStep(sentence)) {
                    result.problems.add(new String[] {sentence, "uses a card step that isn't for this person"});
                    continue;
                }
                if (repeatsCard(sentence)) {
                    result.removed.add(new String[] {sentence, "already on the card"});
                    continue;
                }
                if (sentence.contains("?")) {
                    if (questionsLeft <= 0) {
                        result.removed.add(new String[] {sentence, "too many questions"});
                        continue;
                    }
                    questionsLeft--;
                    kept.add(new Object[] {sentence, false});
                    continue;
                }
                if (!grounding.supports(sentence)) {
                    result.problems.add(new String[] {sentence, "not backed by the guide pages"});
                    continue;
                }
                kept.add(new Object[] {sentence, isStep});
            }
            if (cutOff) result.problems.add(new String[] {"", "cut off before the end"});

            List<String> lines = new ArrayList<>();
            List<String> paragraph = new ArrayList<>();
            int step = 0;
            for (Object[] item : kept) {
                String sentence = (String) item[0];
                boolean isStep = (Boolean) item[1];
                if (isStep) {
                    if (!paragraph.isEmpty()) {
                        lines.add(Util.join(" ", paragraph));
                        paragraph.clear();
                    }
                    step++;
                    lines.add(step + ". " + sentence);
                } else if (!lines.isEmpty() && !lines.get(lines.size() - 1).isEmpty()
                        && Character.isDigit(lines.get(lines.size() - 1).charAt(0)) && !sentence.endsWith("?")) {
                    lines.set(lines.size() - 1, lines.get(lines.size() - 1) + " " + sentence);
                } else {
                    paragraph.add(sentence);
                }
            }
            if (!paragraph.isEmpty()) lines.add(Util.join(" ", paragraph));
            String text = Util.join("\n", lines).trim();
            if (result.problems.isEmpty() && wordCount(text) < minAnswerWords) result.problems.add(new String[] {"", "nothing to add"});
            result.ok = result.problems.isEmpty();
            result.text = result.ok ? text : "";
            return result;
        }

        boolean repeatsCard(String sentence) {
            if (cardWords.isEmpty()) return false;
            Set<String> words = contentWords(sentence);
            return words.size() >= 2 && (double) overlap(words, cardWords) / words.size() > 0.7;
        }
    }
}
