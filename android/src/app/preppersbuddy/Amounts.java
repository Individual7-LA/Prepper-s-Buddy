package app.preppersbuddy;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class Amounts {
    static final double LITERS_PER_GALLON = 3.785;
    static final String TIMES = " \u00d7 ";

    final Map<String, Pattern> patterns = new HashMap<>();
    final Map<String, Integer> numberWords = new HashMap<>();
    final Map<String, String> bleachTexts = new HashMap<>();

    @SuppressWarnings("unchecked")
    public Amounts(String json) {
        Map<String, Object> data = (Map<String, Object>) Json.parse(json);
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("amounts")).entrySet()) {
            patterns.put(e.getKey(), Safety.compile((String) e.getValue(), false));
        }
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("number_words")).entrySet()) {
            numberWords.put(e.getKey(), ((Number) e.getValue()).intValue());
        }
        for (Map.Entry<String, Object> e : ((Map<String, Object>) data.get("bleach_texts")).entrySet()) {
            bleachTexts.put(e.getKey(), (String) e.getValue());
        }
    }

    public static final class Result {
        public String title;
        public String text;
        public String source;
    }

    static final class Num {
        final double value;
        final boolean isFloat;

        Num(double value, boolean isFloat) {
            this.value = value;
            this.isFloat = isFloat;
        }
    }

    Num toNumber(String text) {
        text = text.trim();
        if (numberWords.containsKey(text)) return new Num(numberWords.get(text), false);
        try {
            double value = Double.parseDouble(text);
            return new Num(value, value != Math.floor(value));
        } catch (NumberFormatException e) {
            return null;
        }
    }

    static String show(double value, boolean isFloat) {
        if (isFloat) {
            value = new BigDecimal(value).setScale(1, RoundingMode.HALF_EVEN).doubleValue();
            if (value == Math.floor(value)) isFloat = false;
        }
        if (!isFloat) return String.format(java.util.Locale.US, "%,d", (long) value);
        return String.format(java.util.Locale.US, "%,.1f", value);
    }

    static String show(Num n) {
        return show(n.value, n.isFloat);
    }

    static long[] eighthsFraction(double value) {
        long bestN = 0, bestD = 1;
        double bestError = Double.MAX_VALUE;
        for (long d = 1; d <= 8; d++) {
            long n = Math.round(value * d);
            double error = Math.abs((double) n / d - value);
            if (error < bestError - 1e-12) {
                bestError = error;
                bestN = n;
                bestD = d;
            }
        }
        long g = gcd(Math.abs(bestN), bestD);
        if (g > 1) {
            bestN /= g;
            bestD /= g;
        }
        return new long[] {bestN, bestD};
    }

    static long gcd(long a, long b) {
        return b == 0 ? Math.max(a, 1) : gcd(b, a % b);
    }

    static String eighths(double value) {
        long[] f = eighthsFraction(value);
        long whole = f[0] / f[1];
        long rest = f[0] % f[1];
        if (rest == 0) return String.valueOf(whole);
        String part = rest + "/" + f[1];
        return whole != 0 ? whole + " " + part : part;
    }

    static String teaspoons(double value) {
        long[] f = eighthsFraction(value);
        return eighths(value) + (f[0] <= f[1] ? " teaspoon" : " teaspoons");
    }

    static String clean(String text) {
        return Situation.SPACES.matcher(text.toLowerCase().replace('\u2019', '\'')).replaceAll(" ");
    }

    Matcher find(String name, String text) {
        Matcher m = patterns.get(name).matcher(text);
        return m.find() ? m : null;
    }

    Result water(String text) {
        if (!text.contains("water") || find("WATER_ASK", text) == null) return null;
        if (find("BLEACH", text) != null) return null;
        Num people = null;
        Matcher m = find("FAMILY", text);
        if (m == null) m = find("PEOPLE", text);
        if (m != null) {
            people = toNumber(m.group(1));
        } else if (find("PARTNER", text) != null) {
            people = new Num(2, false);
        } else if ((m = find("ME_AND_OTHERS", text)) != null) {
            Num others = toNumber(m.group(1));
            people = others == null ? new Num(1, false) : new Num(1 + others.value, others.isFloat);
        } else if (find("JUST_ME", text) != null || find("ME_AND", text) != null) {
            people = new Num(1, false);
        }
        Num days = null;
        m = find("TIME", text);
        if (m != null) {
            Num count = toNumber(m.group(1));
            String unit = m.group(2);
            if (count != null) {
                int times = unit.startsWith("week") ? 7 : unit.startsWith("month") ? 30 : 1;
                days = new Num(count.value * times, count.isFloat);
            }
        }
        if (people == null && days == null) return null;
        StringBuilder out = new StringBuilder();
        if (people != null && days != null) {
            Num gallons = new Num(people.value * days.value, people.isFloat || days.isFloat);
            out.append(show(people)).append(people.value == 1 ? " person" : " people").append(TIMES)
               .append(show(days)).append(days.value == 1 ? " day" : " days").append(TIMES)
               .append("1 gallon = ").append(show(gallons)).append(" gallons of water (about ")
               .append(show(Math.rint(gallons.value * LITERS_PER_GALLON), false)).append(" liters).");
        } else if (people != null) {
            out.append(show(people)).append(people.value == 1 ? " person" : " people").append(TIMES)
               .append("1 gallon = ").append(show(people)).append(" gallons of water a day (about ")
               .append(show(Math.rint(people.value * LITERS_PER_GALLON), false)).append(" liters). For 3 days that's ")
               .append(show(new Num(people.value * 3, people.isFloat))).append(" gallons, and for 2 weeks ")
               .append(show(new Num(people.value * 14, people.isFloat))).append(" gallons.");
        } else {
            out.append(show(days)).append(days.value == 1 ? " day" : " days").append(TIMES)
               .append("1 gallon = ").append(show(days)).append(" gallons of water for each person (about ")
               .append(show(Math.rint(days.value * LITERS_PER_GALLON), false)).append(" liters).");
        }
        out.append(" That's 1 gallon per person per day, for drinking and cleaning. Store more in hot weather and for children, ")
           .append("nursing mothers and anyone who is sick.");
        if (find("PETS", text) != null) out.append(" Pets need water too, so store extra for them.");
        Result r = new Result();
        r.title = "Water you need";
        r.text = out.toString();
        r.source = "Ready.gov water guidance.";
        return r;
    }

    String bleachTable(String strength, double gallons) {
        if (Math.abs(gallons - 2) < 1e-9) return strength.equals("6") ? "1/4 teaspoon" : "1/8 teaspoon";
        if (Math.abs(gallons - 4) < 1e-9) return strength.equals("6") ? "1/3 teaspoon" : "1/4 teaspoon";
        if (Math.abs(gallons - 8) < 1e-9) return strength.equals("6") ? "2/3 teaspoon" : "1/2 teaspoon";
        return null;
    }

    String bleachAmount(double gallons, String strength, boolean cloudy, Double liters) {
        long drops;
        if (liters != null && liters <= 1) drops = 2;
        else {
            double perGallon = strength.equals("6") ? 8 : 6;
            drops = (long) Math.ceil(new BigDecimal(gallons * perGallon).setScale(6, RoundingMode.HALF_EVEN).doubleValue());
        }
        if (cloudy) drops *= 2;
        String text = show(drops, false) + " drops";
        String table = cloudy ? null : bleachTable(strength, new BigDecimal(gallons).setScale(6, RoundingMode.HALF_EVEN).doubleValue());
        if (table != null) text += " (" + table + ")";
        return text;
    }

    Result bleach(String text) {
        if (!text.contains("bleach")) return null;
        Matcher m = find("LIQUID", text);
        if (m == null) return null;
        Num amount = toNumber(m.group(1));
        if (amount == null || amount.value <= 0 || amount.value > 10000) return null;
        String unit = m.group(2);
        boolean isGallons = unit.startsWith("gal");
        double gallons = isGallons ? amount.value : amount.value / LITERS_PER_GALLON;
        Double liters = isGallons ? null : amount.value;
        double gallonsRounded = new BigDecimal(gallons).setScale(2, RoundingMode.HALF_EVEN).doubleValue();
        String amountText = isGallons ? show(amount) + " " + (amount.value == 1 ? "gallon" : "gallons")
                : show(amount) + " " + (amount.value == 1 ? "liter" : "liters") + " (about " + show(gallonsRounded, true) + " gallons)";
        Result r = new Result();
        r.title = "Bleach for drinking water";
        r.source = bleachTexts.get("source");
        if (find("BLEACH_NOT_OK", text) != null) {
            r.text = bleachTexts.get("refuse_kind");
            return r;
        }
        if (find("BLEACH_OLD", text) != null) {
            r.text = bleachTexts.get("refuse_old");
            return r;
        }
        boolean cloudy = find("WATER_CLOUDY", text) != null;
        String water = cloudy ? "cloudy, colored or very cold water" : "clear water";
        String lead = cloudy ? "Let it settle and pour it through a clean cloth or coffee filter first. " : "";
        Matcher sm = find("BLEACH_STRENGTH", text);
        if (sm != null) {
            double value = Double.parseDouble(sm.group(1));
            String strength = value == 6 ? "6" : value == 8.25 ? "8.25" : null;
            if (strength == null) {
                r.text = bleachTexts.get("refuse_strength");
                return r;
            }
            r.text = lead + "For " + amountText + " of " + water + " with " + strength + "% bleach: "
                    + bleachAmount(gallons, strength, cloudy, liters) + "." + bleachTexts.get("after");
            return r;
        }
        r.text = lead + "Check the label for the strength. For " + amountText + " of " + water + ": "
                + bleachAmount(gallons, "6", cloudy, liters) + " of 6% bleach, or " + bleachAmount(gallons, "8.25", cloudy, liters)
                + " of 8.25% bleach. For any other strength, boil the water instead." + bleachTexts.get("after");
        return r;
    }

    public Result workOut(String question) {
        String text = clean(question);
        Result r = bleach(text);
        return r != null ? r : water(text);
    }
}
