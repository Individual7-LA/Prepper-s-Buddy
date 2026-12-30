package app.preppersbuddy;

import java.util.ArrayList;
import java.util.List;

public final class Assistant {
    public interface Events {
        void card(String title, String text, String kind);
        void block(String label, String title, String text);
        void sources(List<Guide.Page> pages);
        void status(String text);
        void answer(String text);
        void done(String mode, String cardTitle, long ms);
    }

    public final Guide guide;
    public final Safety safety;
    public final Amounts amounts;

    public Assistant(Guide guide, Safety safety, Amounts amounts) {
        this.guide = guide;
        this.safety = safety;
        this.amounts = amounts;
    }

    public static final class Screen {
        public String title;
        public String text;
        public String kind;
    }

    public static final class Plan {
        public Situation situation;
        public boolean followUp;
        public Safety.Pick pick;
        public List<Guide.Hit> results;
        public Amounts.Result math;
        public List<Screen> screenCards = new ArrayList<>();
        public boolean stopAtCard;
        public String notesCard;
        public String level;
        public double coverage;
        public List<String[]> messages;
        public Guide.Budget budget;
        public String guideText;
        public String asked;
        public int questionsAllowed;
        public String cardOnScreen;
        public List<String[]> fallback = new ArrayList<>();
        public List<String> possible = new ArrayList<>();
        public String approved = "";
        public List<String> hidden = new ArrayList<>();
        public String[] original;
    }

    public static final String ORIGINAL_LABEL = "The card steps this answer is based on";

    public static final String POSSIBLE_TITLE = "Possible emergency";
    public static final String POSSIBLE_CALL_NOW = "Call 911 now. You don't have to answer me first.";
    public static final String POSSIBLE_CALL_IF = "If anyone is in danger or getting worse, call 911.";
    public static final String POSSIBLE_MIGHT_BE = "This might be: ";
    public static final String POSSIBLE_ANSWER = "Answer yes or no and I'll show the steps.";

    static String possibleText(Safety.Possible possible) {
        List<String> names = new ArrayList<>();
        for (Safety.Card card : possible.cards) names.add(card.title);
        String listed = names.size() == 1 ? names.get(0)
                : Util.join(", ", names.subList(0, names.size() - 1)) + " or " + names.get(names.size() - 1);
        return (possible.danger ? POSSIBLE_CALL_NOW : POSSIBLE_CALL_IF) + "\n" + POSSIBLE_MIGHT_BE + listed + ".\n"
                + possible.cards.get(0).check + " " + POSSIBLE_ANSWER;
    }

    Screen redirectScreen(Safety.Card card, List<String> extra) {
        String[] group = safety.redirects.get(card.redirect);
        Screen screen = new Screen();
        screen.title = group[0];
        screen.text = group[1] + (extra.isEmpty() ? "" : "\n" + Util.join("\n", extra));
        screen.kind = "redirect";
        return screen;
    }

    String possibleSource(List<Guide.Turn> history) {
        for (int i = history.size() - 1; i >= 0; i--) {
            Guide.Turn turn = history.get(i);
            if (!POSSIBLE_TITLE.equals(turn.card)) return null;
            String q = turn.q == null ? "" : turn.q;
            if (safety.replyKind(q) == null) return q;
        }
        return null;
    }

    static boolean serious(Safety.Card card) {
        return card.kind.equals("medical") || card.kind.equals("threat") || card.kind.equals("mind");
    }

    static String stripBrackets(String text) {
        return text.replaceAll("^[\\[\\]]+", "").replaceAll("[\\[\\]]+$", "");
    }

    public Plan plan(String question, List<Guide.Turn> history) {
        Plan plan = new Plan();
        question = question.trim();
        if (question.length() > 500) question = question.substring(0, 500);
        if (history.size() > 4) history = history.subList(history.size() - 4, history.size());
        List<Guide.Turn> filled = new ArrayList<>();
        for (Guide.Turn t : history) {
            Guide.Turn copy = new Guide.Turn();
            copy.q = t.q;
            copy.a = t.a;
            copy.card = t.card;
            Safety.Card shown = t.card == null ? null : safety.byTitle.get(t.card);
            if ((copy.a == null || copy.a.trim().isEmpty()) && shown != null && !shown.kind.equals("refuse")) copy.a = shown.textFor(new ArrayList<String>());
            filled.add(copy);
        }
        history = filled;

        Situation situation = new Situation(safety, question);
        boolean followUp = !history.isEmpty() && Situation.isFollowUp(safety, question, situation);
        String lastQuestion = history.isEmpty() || history.get(history.size() - 1).q == null ? "" : history.get(history.size() - 1).q;
        if (followUp) situation.merge(new Situation(safety, lastQuestion));
        plan.situation = situation;
        plan.followUp = followUp;
        List<String> earlier = new ArrayList<>();
        for (Guide.Turn t : history) if (t.card != null && !t.card.isEmpty()) earlier.add(t.card);

        Safety.Pick pick = safety.pick(question, earlier, situation);
        String answeredPossible = null;
        Safety.Possible unsurePossible = null;
        if (!history.isEmpty() && POSSIBLE_TITLE.equals(history.get(history.size() - 1).card) && pick.cards.isEmpty()) {
            answeredPossible = safety.replyKind(question);
            String source = possibleSource(history);
            Safety.Possible before = source != null && ("yes".equals(answeredPossible) || "unsure".equals(answeredPossible))
                    ? safety.possible(source, new Situation(safety, source)) : null;
            if (before != null && ("yes".equals(answeredPossible) || before.cards.size() == 1)) {
                pick = new Safety.Pick();
                pick.cards.add(before.cards.get(0));
            } else if (before != null) {
                unsurePossible = new Safety.Possible();
                unsurePossible.cards = before.cards;
                unsurePossible.danger = true;
            }
        }
        plan.pick = pick;
        boolean refuse = !pick.cards.isEmpty() && pick.cards.get(0).kind.equals("refuse");
        List<Safety.Card> seriousCards = new ArrayList<>();
        List<Safety.Card> quiet = new ArrayList<>();
        for (Safety.Card card : pick.cards) {
            if (serious(card)) seriousCards.add(card);
            else if (card.kind.equals("weather") || card.kind.equals("know")) quiet.add(card);
        }
        Safety.Possible possible = unsurePossible;
        if (!refuse && seriousCards.isEmpty() && answeredPossible == null) {
            possible = safety.possible(question, situation);
            if (possible != null && !quiet.isEmpty() && !possible.danger) possible = null;
        }
        if (possible != null) for (Safety.Card card : possible.cards) plan.possible.add(card.title);

        String searchText = question;
        if ("no".equals(answeredPossible)) {
            String source = possibleSource(history);
            searchText = source != null ? source : question;
        } else if (followUp && pick.cards.isEmpty()) searchText = lastQuestion + " " + question;
        if (!seriousCards.isEmpty()) searchText = seriousCards.get(0).title + " " + question;
        plan.results = guide.search(searchText, 6, situation);
        if (plan.results.isEmpty() && !situation.topics.isEmpty()) plan.results = guide.search(Util.join(" ", situation.topics), 6, situation);
        plan.math = amounts.workOut(followUp && pick.cards.isEmpty() ? searchText : question);

        Safety.Card notesFrom = null;
        if (possible != null && !refuse && seriousCards.isEmpty() && !possible.cards.get(0).redirect.isEmpty()) {
            plan.screenCards.add(redirectScreen(possible.cards.get(0), new ArrayList<String>()));
            plan.stopAtCard = true;
        } else if (possible != null && !refuse && seriousCards.isEmpty()) {
            Screen screen = new Screen();
            screen.title = POSSIBLE_TITLE;
            screen.text = possibleText(possible);
            screen.kind = "possible";
            plan.screenCards.add(screen);
            plan.stopAtCard = possible.danger;
        }
        if (refuse || !seriousCards.isEmpty()) {
            List<Safety.Card> shown = new ArrayList<>();
            if (refuse) shown.add(pick.cards.get(0));
            else shown.addAll(seriousCards);
            for (int i = 0; i < shown.size(); i++) {
                Safety.Card card = shown.get(i);
                if (!card.redirect.isEmpty()) {
                    Screen r = redirectScreen(card, i == 0 ? pick.extra : new ArrayList<String>());
                    boolean dup = false;
                    for (Screen o : plan.screenCards) if (o.title.equals(r.title) && o.text.equals(r.text) && o.kind.equals(r.kind)) dup = true;
                    if (!dup) plan.screenCards.add(r);
                    continue;
                }
                Screen screen = new Screen();
                screen.title = card.title.replace(" (refuse)", "");
                screen.text = Safety.cardForScreen(card, i == 0 ? pick.extra : new ArrayList<String>(), i == 0 ? pick.questions : new ArrayList<String>(), situation.who);
                screen.kind = card.kind;
                plan.screenCards.add(screen);
            }
            plan.stopAtCard = true;
        } else if (!quiet.isEmpty() && possible == null) {
            plan.notesCard = "[" + quiet.get(0).title + "]\n" + quiet.get(0).textFor(situation.who);
            notesFrom = quiet.get(0);
            Screen screen = new Screen();
            screen.title = quiet.get(0).title;
            screen.text = Safety.cardForScreen(quiet.get(0), new ArrayList<String>(), new ArrayList<String>(), situation.who);
            screen.kind = quiet.get(0).kind;
            plan.screenCards.add(screen);
        } else if (followUp && !earlier.isEmpty()) {
            String last = earlier.get(earlier.size() - 1);
            Safety.Card before = safety.byTitle.get(last);
            if (before == null) before = safety.byTitle.get(last + " (refuse)");
            if (before != null && !before.kind.equals("refuse")) {
                plan.notesCard = "[" + before.title + "]\n" + before.textFor(situation.who);
                notesFrom = before;
                plan.original = new String[] {before.title, before.textFor(situation.who)};
            }
        }

        if (!plan.screenCards.isEmpty() && plan.screenCards.get(0).kind.equals("redirect")) plan.results = new ArrayList<>();
        Guide.Relevance relevance = guide.relevance(searchText, plan.results, situation);
        plan.level = relevance.level;
        plan.coverage = relevance.coverage;
        if (plan.notesCard != null || plan.math != null) plan.level = "answer";

        List<String[]> pages;
        if (plan.notesCard != null) {
            String cardTitle = stripBrackets(plan.notesCard.split("\n", -1)[0]);
            List<Guide.Hit> others = new ArrayList<>();
            for (Guide.Hit hit : plan.results) if (!hit.page.t.equals(cardTitle)) others.add(hit);
            List<String[]> all = guide.buildNotes(Guide.sameSubjectFirst(others, cardTitle), situation);
            pages = all.isEmpty() ? all : new ArrayList<>(all.subList(0, 1));
        } else {
            pages = guide.buildNotes(plan.results, situation);
        }
        String mathNote = plan.math == null ? null : "[" + plan.math.title + "]\n" + plan.math.text;
        String onScreen = seriousCards.isEmpty() ? null : seriousCards.get(0).title;
        plan.questionsAllowed = onScreen != null ? 0 : 2;
        plan.budget = new Guide.Budget();
        List<String> noteTexts = new ArrayList<>();
        for (String[] page : pages) noteTexts.add(page[0]);
        plan.messages = Guide.buildMessages(question, noteTexts, followUp ? history : new ArrayList<Guide.Turn>(), plan.notesCard, mathNote, onScreen, plan.budget);
        StringBuilder cardsText = new StringBuilder();
        for (int i = 0; i < plan.screenCards.size(); i++) {
            if (i > 0) cardsText.append('\n');
            cardsText.append(plan.screenCards.get(i).text);
        }
        List<String> given = new ArrayList<>();
        if (plan.notesCard != null) given.add(plan.notesCard);
        if (mathNote != null) given.add(mathNote);
        for (int number : plan.budget.kept) given.add(pages.get(number)[1]);
        plan.guideText = Util.join("\n\n", given) + "\n" + cardsText;
        StringBuilder asked = new StringBuilder();
        if (followUp) for (Guide.Turn t : history) asked.append(t.q == null ? "" : t.q).append(' ');
        asked.append(question);
        plan.asked = asked.toString();
        plan.cardOnScreen = cardsText.toString();
        plan.approved = notesFrom != null ? notesFrom.textFor(situation.who) : "";
        if (notesFrom != null) plan.hidden.addAll(notesFrom.hiddenLines(situation.who));
        for (Safety.Card card : seriousCards) plan.hidden.addAll(card.hiddenLines(situation.who));
        if (plan.notesCard != null && quiet.isEmpty()) {
            String[] parts = plan.notesCard.split("\n", 2);
            plan.fallback.add(new String[] {stripBrackets(parts[0]), parts.length > 1 ? parts[1] : ""});
        }
        if (!plan.results.isEmpty()) {
            Guide.Page page = relevance.page != null ? guide.pages.get(relevance.page) : plan.results.get(0).page;
            if (plan.fallback.isEmpty() || !page.t.equals(plan.fallback.get(0)[0])) plan.fallback.add(new String[] {page.t, page.x});
        }
        return plan;
    }

    public void ask(String question, List<Guide.Turn> history, Brain brain, final Events events) throws Exception {
        long started = System.currentTimeMillis();
        Plan plan = plan(question, history);
        String firstCard = plan.screenCards.isEmpty() ? null : plan.screenCards.get(0).title;
        for (Screen card : plan.screenCards) events.card(card.title, card.text, card.kind);
        if (plan.math != null) events.block("Worked out by the app", plan.math.title, plan.math.text + " Source: " + plan.math.source);
        if (!plan.level.equals("none") || plan.stopAtCard) {
            List<Guide.Page> pages = new ArrayList<>();
            for (int i = 0; i < Math.min(4, plan.results.size()); i++) pages.add(plan.results.get(i).page);
            events.sources(pages);
        }
        if (plan.stopAtCard) {
            events.done("card", firstCard, System.currentTimeMillis() - started);
            return;
        }
        if (plan.level.equals("none")) {
            events.block("", "Not in the guide", safety.texts.get("not_covered"));
            events.done("none", firstCard, System.currentTimeMillis() - started);
            return;
        }
        if (plan.level.equals("related")) {
            String[] page = plan.fallback.get(plan.fallback.size() - 1);
            events.block(safety.texts.get("related"), page[0], page[1]);
            events.done("related", firstCard, System.currentTimeMillis() - started);
            return;
        }
        if (brain == null || !brain.ready || plan.messages == null) {
            String label = plan.messages != null ? safety.texts.get("guide") : safety.texts.get("too_long");
            for (String[] page : plan.fallback) events.block(label, page[0], page[1]);
            events.done("search", firstCard, System.currentTimeMillis() - started);
            return;
        }
        events.status("Buddy AI is writing an answer and checking it against the guide pages...");
        final StringBuilder raw = new StringBuilder();
        brain.stream(plan.messages, Guide.ANSWER_TOKENS, new Brain.Pieces() {
            @Override
            public void piece(String text) {
                raw.append(text);
            }
        });
        boolean cutOff = brain.lastCount < 0 || brain.lastCount >= Guide.ANSWER_TOKENS;
        Safety.AnswerCheck checker = safety.new AnswerCheck(plan.questionsAllowed, plan.cardOnScreen, plan.guideText, plan.asked, plan.approved, plan.hidden);
        Safety.Checked result = checker.check(raw.toString(), cutOff);
        if (brain.lastError != null) result.ok = false;
        if (!result.ok && brain.lastError == null && result.problems.size() == 1 && "nothing to add".equals(result.problems.get(0)[1])) {
            if (plan.screenCards.isEmpty()) for (String[] page : plan.fallback) events.block(safety.texts.get("guide"), page[0], page[1]);
            events.done(plan.screenCards.isEmpty() ? "search" : "card", firstCard, System.currentTimeMillis() - started);
            return;
        }
        if (result.ok) {
            events.answer(result.text);
            if (plan.original != null) events.block(ORIGINAL_LABEL, plan.original[0], plan.original[1]);
            events.done("buddy", firstCard, System.currentTimeMillis() - started);
            return;
        }
        for (String[] page : plan.fallback) events.block(safety.texts.get("rejected"), page[0], page[1]);
        events.done("rejected", firstCard, System.currentTimeMillis() - started);
    }
}
