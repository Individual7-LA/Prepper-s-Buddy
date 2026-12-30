import app.preppersbuddy.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.GZIPInputStream;

public class TriggerRun {
    public static void main(String[] args) throws Exception {
        String assets = args[0];
        String pack = new String(new GZIPInputStream(new FileInputStream(assets + "/pack.bin")).readAllBytes(), StandardCharsets.UTF_8);
        String json = new String(Files.readAllBytes(Paths.get(assets + "/safety.json")), StandardCharsets.UTF_8);
        Safety safety = new Safety(json);
        Assistant asst = new Assistant(new Guide(Guide.readPages(pack), safety), safety, new Amounts(json));
        List<String> lines = Files.readAllLines(Paths.get(args[1]), StandardCharsets.UTF_8);
        try (PrintWriter out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(args[2]), StandardCharsets.UTF_8))) {
            for (String q : lines) {
                Assistant.Plan p = asst.plan(q, new ArrayList<>());
                List<String> titles = new ArrayList<>();
                for (Assistant.Screen s : p.screenCards) titles.add(s.title);
                out.println(String.join("\t", titles) + "|" + String.join("\t", p.possible));
            }
        }
    }
}
