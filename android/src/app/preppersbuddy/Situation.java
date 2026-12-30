package app.preppersbuddy;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class Situation {
    static final List<String> GENERIC_TOPICS = Arrays.asList("car", "food", "water", "bite");
    static final Pattern SPACES = Safety.compile("\\s+", false);
    static final Pattern WORDS = Safety.compile("[a-z0-9']+", false);

    public final String text;
    public final Map<String, List<String>> spans = new LinkedHashMap<>();
    public final List<String> topics = new ArrayList<>();
    public final List<String> who = new ArrayList<>();
    public Integer temperatureF;
    public boolean petPatient;
    public boolean prepare;
    public boolean happening;

    public static String normalize(String text) {
        String t = text.toLowerCase().replace('\u2019', '\'').replace('\u2018', '\'');
        return SPACES.matcher(t).replaceAll(" ");
    }

    public static Map<String, List<String>> topicSpans(Safety safety, String raw) {
        String text = normalize(raw);
        Map<String, List<String>> found = new LinkedHashMap<>();
        for (int i = 0; i < safety.topicNames.size(); i++) {
            String name = safety.topicNames.get(i);
            String checked = text;
            Pattern ignore = safety.ignoreFor.get(name);
            if (ignore != null) checked = ignore.matcher(checked).replaceAll(" ");
            Matcher m = safety.topicPatterns.get(i).matcher(checked);
            List<String> list = new ArrayList<>();
            while (m.find()) list.add(m.group());
            if (!list.isEmpty()) found.put(name, list);
        }
        return found;
    }

    public static List<String> topicsIn(Safety safety, String raw) {
        return new ArrayList<>(topicSpans(safety, raw).keySet());
    }

    public static List<String> whoIn(Safety safety, String raw) {
        String text = normalize(raw);
        List<String> found = new ArrayList<>();
        for (int i = 0; i < safety.whoNames.size(); i++) {
            if (safety.whoPatterns.get(i).matcher(text).find()) found.add(safety.whoNames.get(i));
        }
        return found;
    }

    public Situation(Safety safety, String question) {
        text = normalize(question);
        spans.putAll(topicSpans(safety, text));
        topics.addAll(spans.keySet());
        who.addAll(whoIn(safety, text));
        String temperatureText = null;
        if (!safety.notWeatherTemp.matcher(text).find()) {
            Matcher m = safety.temperature.matcher(text);
            if (m.find()) {
                String unit = m.group(3).replace("degrees", "").replace("degree", "");
                int value = Integer.parseInt(m.group(2));
                if (m.group(1) != null) value = -value;
                if (unit.contains("c")) value = (int) Math.rint(value * 9.0 / 5 + 32);
                temperatureF = value;
                temperatureText = m.group();
            }
        }
        if (temperatureF != null) {
            String[] names = {"cold", "heat"};
            boolean[] needed = {temperatureF <= 40, temperatureF >= 90};
            for (int i = 0; i < 2; i++) {
                if (!needed[i]) continue;
                if (!topics.contains(names[i])) topics.add(names[i]);
                List<String> list = spans.get(names[i]);
                if (list == null) {
                    list = new ArrayList<>();
                    spans.put(names[i], list);
                }
                list.add(temperatureText);
            }
        }
        petPatient = petIsPatient(safety, text);
        if (petPatient && !who.contains("pet")) who.add("pet");
        prepare = safety.prepare.matcher(text).find();
        happening = safety.happening.matcher(text).find();
    }

    static boolean petIsPatient(Safety safety, String text) {
        if (safety.personHurtByPet.matcher(text).find()) return false;
        for (Pattern p : safety.petPatient) if (p.matcher(text).find()) return true;
        return false;
    }

    public List<String> mainTopics() {
        List<String> main = new ArrayList<>();
        for (String topic : topics) if (!GENERIC_TOPICS.contains(topic)) main.add(topic);
        return main.isEmpty() ? new ArrayList<>(topics) : main;
    }

    public Situation merge(Situation earlier) {
        for (String topic : earlier.topics) {
            if (!topics.contains(topic)) topics.add(topic);
            List<String> from = earlier.spans.get(topic);
            if (from == null) continue;
            List<String> list = spans.get(topic);
            if (list == null) {
                list = new ArrayList<>();
                spans.put(topic, list);
            }
            list.addAll(from);
        }
        for (String w : earlier.who) if (!who.contains(w)) who.add(w);
        if (temperatureF == null) temperatureF = earlier.temperatureF;
        petPatient = petPatient || earlier.petPatient;
        return this;
    }

    public static boolean isFollowUp(Safety safety, String question, Situation situation) {
        String text = normalize(question);
        int count = 0;
        Matcher m = WORDS.matcher(text);
        while (m.find()) count++;
        boolean own = false;
        for (String topic : situation.topics) if (!topic.equals("car")) own = true;
        if (safety.answerStart.matcher(text).lookingAt()) return true;
        if (safety.followUpStart.matcher(text).lookingAt() && (!own || count <= 7)) return true;
        if (!own && count <= 10) return true;
        if (!own && safety.pointsBack.matcher(text).find() && count <= 16) return true;
        return false;
    }
}
