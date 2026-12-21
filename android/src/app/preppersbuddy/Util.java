package app.preppersbuddy;

import java.util.Map;

final class Util {
    static String join(String separator, Iterable<String> parts) {
        StringBuilder out = new StringBuilder();
        boolean first = true;
        for (String part : parts) {
            if (!first) out.append(separator);
            out.append(part);
            first = false;
        }
        return out.toString();
    }

    static <K, V> V get(Map<K, V> map, K key, V otherwise) {
        V value = map.get(key);
        return value == null && !map.containsKey(key) ? otherwise : value;
    }
}
