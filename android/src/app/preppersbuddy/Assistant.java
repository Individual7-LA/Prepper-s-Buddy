package app.preppersbuddy;

import java.util.ArrayList;
import java.util.List;

public final class Assistant {
    public interface Events {
        void card(String title, String text, String kind);
        void sources(List<Guide.Page> pages);
        void piece(String text);
        void done(String mode, String cardTitle, long ms, int dropped);
    }

    public final Guide guide;
    public final Safety safety;

    public Assistant(Guide guide, Safety safety) {
        this.guide = guide;
        this.safety = safety;
    }

    public static final class Plan {
        public Safety.Pick pick;
        public List<Guide.Hit> results;
        public String cardTitle;
        public String cardText;
        public boolean stopAtCard;
        public List<String[]> messages;
        public String guideText;
        public String asked;
        public int questionsAllowed;
        public String cardOnScreen;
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
            if ((copy.a == null || copy.a.trim().isEmpty()) && shown != null && !shown.kind.equals("refuse")) copy.a = shown.text();
            filled.add(copy);
        }
        history = filled;
        List<String> earlier = new ArrayList<>();
        for (Guide.Turn t : history) if (t.card != null && !t.card.isEmpty()) earlier.add(t.card);

        Safety.Pick pick = safety.pick(question, earlier);
        Safety.Card card = pick.card;
        plan.pick = pick;
        boolean serious = card != null && (card.kind.equals("medical") || card.kind.equals("threat") || card.kind.equals("mind"));

        String searchText = question;
        if (card == null && !history.isEmpty() && Guide.whitespaceWords(question).size() <= 12) {
            searchText = history.get(history.size() - 1).q + " " + question;
        }
        if (serious) searchText = card.title + " " + question;
        plan.results = guide.search(searchText, 6);

        if (card != null && (serious || card.kind.equals("refuse"))) {
            plan.cardTitle = card.title.replace(" (refuse)", "");
            plan.cardText = Safety.cardForScreen(card, pick.extra, pick.questions);
            plan.stopAtCard = true;
        } else if (!earlier.isEmpty() && !searchText.equals(question)) {
            String last = earlier.get(earlier.size() - 1);
            Safety.Card before = safety.byTitle.get(last);
            if (before == null) before = safety.byTitle.get(last + " (refuse)");
            if (before != null && !before.kind.equals("refuse")) plan.cardText = "[" + before.title + "]\n" + before.text();
        }

        String onScreen = serious ? card.title : null;
        plan.questionsAllowed = onScreen != null ? 0 : 2;
        String notesCard = card != null ? "[" + card.title + "]\n" + card.text() : plan.cardText;
        plan.messages = Guide.buildMessages(question, plan.results, history, notesCard, onScreen);
        plan.guideText = plan.messages.get(plan.messages.size() - 1)[1] + "\n" + (plan.cardText == null ? "" : plan.cardText);
        StringBuilder asked = new StringBuilder();
        for (Guide.Turn t : history) asked.append(t.q).append(' ');
        asked.append(question);
        plan.asked = asked.toString();
        plan.cardOnScreen = onScreen != null ? plan.cardText : "";
        return plan;
    }

    public void ask(String question, List<Guide.Turn> history, Brain brain, final Events events) throws Exception {
        long started = System.currentTimeMillis();
        Plan plan = plan(question, history);
        if (plan.stopAtCard) events.card(plan.cardTitle, plan.cardText, plan.pick.card.kind);
        List<Guide.Page> pages = new ArrayList<>();
        for (int i = 0; i < Math.min(4, plan.results.size()); i++) pages.add(plan.results.get(i).page);
        events.sources(pages);
        if (plan.stopAtCard) {
            events.done("card", plan.cardTitle, System.currentTimeMillis() - started, 0);
            return;
        }
        if (brain == null || !brain.ready) {
            events.done("search", plan.cardTitle, System.currentTimeMillis() - started, 0);
            return;
        }
        final Safety.SafeStream safe = safety.new SafeStream(plan.questionsAllowed, plan.cardOnScreen, plan.guideText, plan.asked);
        brain.stream(plan.messages, 320, new Brain.Pieces() {
            @Override
            public void piece(String text) {
                String shown = safe.feed(text);
                if (!shown.isEmpty()) events.piece(shown);
            }
        });
        String shown = safe.finish();
        if (!shown.isEmpty()) events.piece(shown);
        events.done("buddy", plan.cardTitle, System.currentTimeMillis() - started, safe.dropped.size());
    }
}
