package app.preppersbuddy;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.zip.GZIPInputStream;

public class MainActivity extends Activity {
    int BG, TEXT, GRAY, LINE, FIELD;
    static final int GOLD = Color.parseColor("#e0a43a");
    static final int ARROW = Color.parseColor("#1a1405");
    boolean dark;

    void pickColors() {
        dark = (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
            == android.content.res.Configuration.UI_MODE_NIGHT_YES;
        BG = Color.parseColor(dark ? "#171613" : "#faf8f3");
        TEXT = Color.parseColor(dark ? "#ece8df" : "#24211c");
        GRAY = Color.parseColor(dark ? "#a09a8e" : "#6f6a60");
        LINE = Color.parseColor(dark ? "#302d27" : "#e4dfd3");
        FIELD = Color.parseColor(dark ? "#221f1b" : "#f1ede4");
    }

    static final String MODEL_FILE = "prepperbuddy-1.7b-q4_k_m.gguf";
    static final String MODEL_URL = "https://huggingface.co/individual7-la/preppers-buddy/resolve/main/prepperbuddy-1.7b-q4_k_m.gguf";
    static final long MODEL_SIZE = 1107410624L;
    static final String MODEL_SHA256 = "f1571daaa2b4bcb9c28785118ba41338078c735497c39083889a7f1b37614f67";


    static Assistant assistant;
    static Brain brain;
    static boolean brainStarting;
    static boolean downloading;

    final Handler ui = new Handler(Looper.getMainLooper());
    final List<Guide.Turn> history = new ArrayList<>();
    LinearLayout chat;
    ScrollView scroll;
    TextView statusLine;
    TextView getButton;
    String brainText = "";
    static String downloadNote = "";
    EditText box;
    Button askButton;
    TextView newLink;
    View current;
    boolean busy;

    int dp(float value) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, getResources().getDisplayMetrics());
    }

    GradientDrawable shape(int fill, int radius, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radius));
        if (strokeColor != 0) d.setStroke(dp(1), strokeColor);
        return d;
    }

    TextView text(String value, int color, float size, boolean bold) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextColor(color);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        t.setLineSpacing(0, 1.15f);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    ImageView logo(int size, LinearLayout into, LinearLayout.LayoutParams params) {
        ImageView image = new ImageView(this);
        image.setImageResource(R.drawable.logo);
        params.width = dp(size);
        params.height = dp(size);
        into.addView(image, params);
        return image;
    }

    TextView link(String label) {
        TextView t = text(label, TEXT, 14, true);
        t.setPaintFlags(t.getPaintFlags() | android.graphics.Paint.UNDERLINE_TEXT_FLAG);
        t.setPadding(dp(12), dp(12), dp(12), dp(12));
        return t;
    }

    void setAskEnabled(boolean on) {
        askButton.setEnabled(on);
        askButton.setAlpha(on ? 1f : 0.4f);
    }

    LinearLayout.LayoutParams wide(int top) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(top);
        return p;
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        pickColors();
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        if (!dark) getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(BG);

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setBackgroundColor(BG);
        top.setPadding(dp(20), 0, dp(8), 0);
        logo(20, top, new LinearLayout.LayoutParams(0, 0));
        TextView name = text("Prepper's Buddy", TEXT, 15, true);
        name.setPadding(dp(8), 0, 0, 0);
        top.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        newLink = text("Start over", GRAY, 14, false);
        newLink.setPadding(dp(12), dp(12), dp(12), dp(12));
        newLink.setVisibility(View.GONE);
        newLink.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                newConversation();
            }
        });
        top.addView(newLink);
        page.addView(top, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48)));

        scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        chat = new LinearLayout(this);
        chat.setOrientation(LinearLayout.VERTICAL);
        chat.setPadding(dp(20), dp(12), dp(20), dp(16));
        scroll.addView(chat, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        page.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        LinearLayout bottom = new LinearLayout(this);
        bottom.setOrientation(LinearLayout.HORIZONTAL);
        bottom.setGravity(Gravity.CENTER_VERTICAL);
        bottom.setBackground(shape(FIELD, 14, LINE));
        bottom.setPadding(dp(10), dp(4), dp(6), dp(4));
        box = new EditText(this);
        box.setHint("Describe what's happening");
        box.setHintTextColor(GRAY);
        box.setTextColor(TEXT);
        box.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        box.setBackground(null);
        box.setMinHeight(dp(48));
        box.setPadding(dp(10), dp(10), dp(10), dp(10));
        box.setMaxLines(4);
        box.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        box.setImeOptions(EditorInfo.IME_ACTION_SEND);
        box.setRawInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        box.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView v, int action, KeyEvent event) {
                sendTyped();
                return true;
            }
        });
        LinearLayout.LayoutParams boxParams = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        boxParams.rightMargin = dp(6);
        bottom.addView(box, boxParams);
        askButton = new Button(this);
        askButton.setText("\u2191");
        askButton.setContentDescription("Ask");
        askButton.setTextColor(ARROW);
        askButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        askButton.setTypeface(Typeface.DEFAULT_BOLD);
        askButton.setPadding(0, 0, 0, 0);
        askButton.setMinWidth(0);
        askButton.setMinimumWidth(0);
        askButton.setMinHeight(0);
        askButton.setMinimumHeight(0);
        askButton.setStateListAnimator(null);
        askButton.setBackground(shape(GOLD, 10, 0));
        askButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendTyped();
            }
        });
        bottom.addView(askButton, new LinearLayout.LayoutParams(dp(40), dp(40)));
        LinearLayout.LayoutParams bottomParams = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bottomParams.setMargins(dp(16), dp(4), dp(16), dp(6));
        page.addView(bottom, bottomParams);
        TextView note = text("Covers disasters only. If someone is hurt or sick, call 911.", GRAY, 12, false);
        note.setGravity(Gravity.CENTER_HORIZONTAL);
        note.setPadding(dp(16), 0, dp(16), dp(10));
        page.addView(note, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        setContentView(page);
        showWelcome();
        if (brain != null && brain.ready) setState("Buddy AI ready");

        new Thread(new Runnable() {
            @Override
            public void run() {
                loadAssistant();
                if (modelFile().length() == MODEL_SIZE) startBrain();
            }
        }).start();
    }

    File modelFile() {
        return new File(new File(getFilesDir(), "models"), MODEL_FILE);
    }

    synchronized void loadAssistant() {
        if (assistant != null) return;
        try {
            String safetyJson = readAsset("safety.json", false);
            Safety safety = new Safety(safetyJson);
            Guide guide = new Guide(Guide.readPages(readAsset("pack.bin", true)), safety);
            assistant = new Assistant(guide, safety, new Amounts(safetyJson));
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    String readAsset(String name, boolean gzip) throws Exception {
        InputStream in = getAssets().open(name);
        if (gzip) in = new GZIPInputStream(in);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }

    void setState(final String value) {
        brainText = value;
        refreshStatus();
    }

    String statusText() {
        if (!brainText.isEmpty()) return brainText;
        if (downloading || !downloadNote.isEmpty()) return downloadNote.isEmpty() ? "Downloading Buddy AI..." : downloadNote;
        if (modelFile().length() == MODEL_SIZE) return "Works offline";
        String text = "Works offline. Buddy AI (1.1 GB, Wi-Fi is best) can write answers for your situation.";
        ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
        ((ActivityManager) getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(memory);
        if (memory.totalMem < 3500L * 1024 * 1024) text += " This phone has less than 4 GB of memory, so it may not run.";
        return text;
    }

    void refreshStatus() {
        ui.post(new Runnable() {
            @Override
            public void run() {
                if (statusLine != null) statusLine.setText(statusText());
                if (getButton != null) getButton.setVisibility(modelFile().length() == MODEL_SIZE || downloading ? View.GONE : View.VISIBLE);
            }
        });
    }

    boolean cpuHasDotProduct() {
        try {
            BufferedReader reader = new BufferedReader(new FileReader("/proc/cpuinfo"));
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.startsWith("Features") && line.contains("asimddp")) {
                    reader.close();
                    return true;
                }
            }
            reader.close();
        } catch (Exception ignored) {
        }
        return false;
    }

    void startBrain() {
        synchronized (MainActivity.class) {
            if (brainStarting || (brain != null && brain.ready)) return;
            brainStarting = true;
        }
        setState("Starting Buddy AI...");
        String folder = getApplicationInfo().nativeLibraryDir;
        List<String> choices = new ArrayList<>();
        if (cpuHasDotProduct()) choices.add(folder + "/libbrain-fast.so");
        choices.add(folder + "/libbrain-basic.so");
        String program = null;
        for (String choice : choices) {
            if (Brain.exists(choice) && Brain.canRun(choice)) {
                program = choice;
                break;
            }
        }
        int threads = Math.max(1, Math.min(4, Runtime.getRuntime().availableProcessors()));
        Brain started = program == null ? null : new Brain(program, modelFile().getAbsolutePath(), threads);
        if (started != null && started.ready) {
            try {
                List<String[]> warm = new ArrayList<>();
                warm.add(new String[] {"system", Guide.SYSTEM_PROMPT});
                warm.add(new String[] {"user", "hi"});
                started.stream(warm, 1, new Brain.Pieces() {
                    @Override
                    public void piece(String text) {
                    }
                });
            } catch (Exception ignored) {
            }
            brain = started;
            setState("Buddy AI ready");
        } else {
            setState("Buddy AI couldn't start");
        }
        brainStarting = false;
    }

    void showWelcome() {
        chat.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, 0);
        lp.gravity = Gravity.CENTER_HORIZONTAL;
        logo(72, chat, lp);
        TextView title = text("What's happening?", TEXT, 24, true);
        title.setGravity(Gravity.CENTER_HORIZONTAL);
        chat.addView(title, wide(14));
        statusLine = text(statusText(), GRAY, 14, false);
        statusLine.setGravity(Gravity.CENTER_HORIZONTAL);
        chat.addView(statusLine, wide(10));
        getButton = null;
        if (modelFile().length() != MODEL_SIZE) {
            getButton = link("Get Buddy AI");
            getButton.setVisibility(downloading ? View.GONE : View.VISIBLE);
            getButton.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    startDownload();
                }
            });
            LinearLayout.LayoutParams p = fit(2);
            p.gravity = Gravity.CENTER_HORIZONTAL;
            chat.addView(getButton, p);
        }
    }

    void startDownload() {
        if (downloading) return;
        downloading = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        downloadNote = "Downloading Buddy AI...";
        refreshStatus();
        new Thread(new Runnable() {
            @Override
            public void run() {
                String error = null;
                try {
                    download();
                } catch (Exception e) {
                    error = e.getMessage() == null ? "The download stopped." : e.getMessage();
                }
                final String problem = error;
                downloading = false;
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        downloadNote = problem != null ? problem + " Check the connection and tap Get Buddy AI again. It picks up where it stopped." : "";
                        refreshStatus();
                    }
                });
                if (problem == null) startBrain();
            }
        }).start();
    }

    void download() throws Exception {
        File folder = modelFile().getParentFile();
        folder.mkdirs();
        File partial = new File(folder, MODEL_FILE + ".part");
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long have = partial.exists() ? partial.length() : 0;
        if (have >= MODEL_SIZE) {
            partial.delete();
            have = 0;
        }
        byte[] buf = new byte[1 << 16];
        if (have > 0) {
            InputStream old = new FileInputStream(partial);
            int n;
            while ((n = old.read(buf)) > 0) digest.update(buf, 0, n);
            old.close();
        }
        HttpURLConnection connection = (HttpURLConnection) new URL(MODEL_URL).openConnection();
        connection.setRequestProperty("User-Agent", "PreppersBuddy/2.0 Android");
        connection.setConnectTimeout(30000);
        connection.setReadTimeout(60000);
        if (have > 0) connection.setRequestProperty("Range", "bytes=" + have + "-");
        int status = connection.getResponseCode();
        if (status != 200 && status != 206) throw new Exception("The download didn't start (error " + status + ").");
        if (have > 0 && status != 206) {
            have = 0;
            digest.reset();
        }
        InputStream in = connection.getInputStream();
        OutputStream out = new FileOutputStream(partial, have > 0);
        long done = have;
        long lastShown = 0;
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
            digest.update(buf, 0, n);
            done += n;
            if (done - lastShown > (2 << 20) || done == MODEL_SIZE) {
                lastShown = done;
                final long now = done;
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        downloadNote = "Downloading Buddy AI: " + (now >> 20) + " of " + (MODEL_SIZE >> 20) + " MB";
                        refreshStatus();
                    }
                });
            }
        }
        out.close();
        in.close();
        StringBuilder hex = new StringBuilder();
        for (byte b : digest.digest()) hex.append(String.format("%02x", b));
        if (done != MODEL_SIZE || !hex.toString().equals(MODEL_SHA256)) {
            partial.delete();
            throw new Exception("The download didn't match the Buddy AI file.");
        }
        if (!partial.renameTo(modelFile())) throw new Exception("Couldn't save Buddy AI.");
    }

    void newConversation() {
        if (busy) return;
        history.clear();
        current = null;
        chat.removeAllViews();
        newLink.setVisibility(View.GONE);
        showWelcome();
        scroll.post(new Runnable() {
            @Override
            public void run() {
                scroll.scrollTo(0, 0);
            }
        });
    }

    void sendTyped() {
        String question = box.getText().toString().trim();
        if (question.isEmpty() || busy) return;
        box.setText("");
        ask(question);
    }

    void scrollDown() {
        scroll.post(new Runnable() {
            @Override
            public void run() {
                scroll.scrollTo(0, current == null ? 0 : Math.max(0, current.getTop() - dp(8)));
            }
        });
    }

    static final java.util.regex.Pattern STEP = java.util.regex.Pattern.compile("^\\d+\\.\\s+");

    LinearLayout.LayoutParams fit(int top) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(top);
        return p;
    }

    static final java.util.regex.Pattern WARNING = java.util.regex.Pattern.compile("^(never|don'?t|do not)\\b", java.util.regex.Pattern.CASE_INSENSITIVE);

    static String sourceName(String line) {
        String name = line.replace("Source:", "").trim();
        return name.endsWith(".") ? name.substring(0, name.length() - 1) : name;
    }

    LinearLayout block(String label) {
        LinearLayout inside = new LinearLayout(this);
        inside.setOrientation(LinearLayout.VERTICAL);
        if (!label.isEmpty()) inside.addView(text(label, GRAY, 14, false));
        return inside;
    }

    TextView words(String value, float size, boolean bold, int top, LinearLayout into) {
        TextView t = text(value, TEXT, size, bold);
        t.setTextIsSelectable(true);
        into.addView(t, wide(top));
        return t;
    }

    View card(String title, String body) {
        List<String> steps = new ArrayList<>();
        StringBuilder other = new StringBuilder();
        String source = "";
        for (String raw : body.split("\n")) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            if (STEP.matcher(line).find()) steps.add(STEP.matcher(line).replaceFirst(""));
            else if (line.startsWith("Source:")) source = line;
            else other.append(other.length() > 0 ? "\n" : "").append(line);
        }
        String label = steps.isEmpty() ? "" : "Emergency card" + (source.isEmpty() ? "" : " \u00b7 " + sourceName(source));
        if (steps.isEmpty() && title.contains(": ")) {
            label = title.substring(0, title.indexOf(": "));
            String rest = title.substring(title.indexOf(": ") + 2);
            title = rest.substring(0, 1).toUpperCase(java.util.Locale.US) + rest.substring(1);
        }
        LinearLayout inside = block(label);
        words(title, 21, true, label.isEmpty() ? 0 : 6, inside);
        for (int i = 0; i < steps.size(); i++) {
            String step = (i + 1) + ". " + steps.get(i);
            if (i == 0) words(step, 19, true, 10, inside);
            else words(step, 16, WARNING.matcher(steps.get(i)).find(), 10, inside);
        }
        if (other.length() > 0) words(other.toString(), 16, false, 10, inside);
        return inside;
    }

    View page(String title, String body) {
        StringBuilder text = new StringBuilder();
        String source = "";
        for (String raw : body.split("\n")) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            if (line.startsWith("Source:")) { source = line; continue; }
            text.append(text.length() > 0 ? "\n" : "").append(line);
        }
        LinearLayout inside = block("Field guide" + (source.isEmpty() ? "" : " \u00b7 " + sourceName(source)));
        words(title, 17, true, 6, inside);
        words(text.toString(), 16, false, 8, inside);
        return inside;
    }

    View notice(String title, String body) {
        LinearLayout inside = block("");
        words(title, 21, true, 0, inside);
        words(body, 16, false, 10, inside);
        return inside;
    }

    void ask(final String question) {
        if (busy || assistant == null) return;
        busy = true;
        setAskEnabled(false);
        if (history.isEmpty()) {
            chat.removeAllViews();
            chat.setGravity(Gravity.TOP);
            statusLine = null;
            getButton = null;
        }
        newLink.setVisibility(View.VISIBLE);

        final LinearLayout turnBox = new LinearLayout(this);
        turnBox.setOrientation(LinearLayout.VERTICAL);
        chat.addView(turnBox, wide(chat.getChildCount() == 0 ? 4 : 28));
        current = turnBox;
        TextView asked = text(question, GRAY, 16, false);
        asked.setTextIsSelectable(true);
        turnBox.addView(asked, wide(0));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams logoParams = new LinearLayout.LayoutParams(0, 0);
        logoParams.rightMargin = dp(12);
        logoParams.topMargin = dp(2);
        logo(26, row, logoParams);
        final LinearLayout answers = new LinearLayout(this);
        answers.setOrientation(LinearLayout.VERTICAL);
        row.addView(answers, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        turnBox.addView(row, wide(14));

        final boolean useAi = brain != null && brain.ready;
        final LinearLayout answerBox = block("");
        final TextView answerTag = text("Buddy AI \u00b7 checked against the field guide", GRAY, 14, false);
        answerTag.setVisibility(View.GONE);
        answerBox.addView(answerTag);
        final TextView answer = words(useAi ? "Thinking..." : "", 16, false, 0, answerBox);
        answerBox.setVisibility(useAi ? View.VISIBLE : View.GONE);
        answers.addView(answerBox, wide(0));
        final Set<String> cardTitles = new HashSet<>();
        scrollDown();

        final Guide.Turn turn = new Guide.Turn();
        turn.q = question;
        final List<Guide.Turn> earlier = new ArrayList<>(history);
        final StringBuilder answerText = new StringBuilder();
        final List<Guide.Page> sources = new ArrayList<>();

        new Thread(new Runnable() {
            @Override
            public void run() {
                String failure = null;
                final boolean[] noticeShown = {false};
                final boolean[] labelShown = {false};
                try {
                    assistant.ask(question, earlier, useAi ? brain : null, new Assistant.Events() {
                        int cardsShown = 0;

                        @Override
                        public void card(final String title, final String body, final String kind) {
                            if (turn.card == null) turn.card = title;
                            cardTitles.add(title);
                            final int at = cardsShown++;
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    answers.addView(MainActivity.this.card(title, body), at, wide(at == 0 ? 0 : 20));
                                    if ("refuse".equals(kind)) answerBox.setVisibility(View.GONE);
                                    scrollDown();
                                }
                            });
                        }

                        @Override
                        public void block(final String label, final String title, final String body) {
                            if (cardTitles.contains(title)) return;
                            final boolean notice = label.isEmpty();
                            final boolean math = label.startsWith("Worked out");
                            final int at = cardsShown;
                            if (math) cardsShown++;
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    if (notice) {
                                        answerBox.setVisibility(View.GONE);
                                        answerText.setLength(0);
                                        noticeShown[0] = true;
                                        answers.addView(MainActivity.this.notice(title.isEmpty() ? "Not in the guide" : title, body), wide(0));
                                    } else if (math) {
                                        answers.addView(MainActivity.this.card(label + ": " + title, body), at, wide(at == 0 ? 0 : 20));
                                    } else {
                                        if (answerText.length() == 0) answerBox.setVisibility(View.GONE);
                                        if (!labelShown[0]) {
                                            if (!label.equals("From the field guide")) answers.addView(text(label, GRAY, 14, false), wide(20));
                                            answers.addView(page(title, body), wide(20));
                                            labelShown[0] = true;
                                        }
                                    }
                                    scrollDown();
                                }
                            });
                        }

                        @Override
                        public void sources(List<Guide.Page> pages) {
                            sources.addAll(pages);
                        }

                        @Override
                        public void status(final String text) {
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    answerBox.setVisibility(View.VISIBLE);
                                    answer.setText(text);
                                }
                            });
                        }

                        @Override
                        public void answer(String text) {
                            answerText.setLength(0);
                            answerText.append(text);
                            final String now = text;
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    answerBox.setVisibility(View.VISIBLE);
                                    answerTag.setVisibility(View.VISIBLE);
                                    answer.setText(now);
                                    scrollDown();
                                }
                            });
                        }

                        @Override
                        public void done(String how, String cardTitle, long ms) {
                            if (cardTitle != null) turn.card = cardTitle;
                        }
                    });
                } catch (Exception e) {
                    failure = "Something went wrong while answering.";
                }
                final String problem = failure;
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        if (noticeShown[0] || answerText.length() == 0) answerTag.setVisibility(View.GONE);
                        finish(answers, answerBox, noticeShown[0] ? "" : answerText.toString(), sources, problem, turn);
                    }
                });
            }
        }).start();
    }

    void finish(LinearLayout turnBox, View answerBox, String answerText, List<Guide.Page> sources, String problem, Guide.Turn turn) {
        if (answerText.trim().isEmpty()) answerBox.setVisibility(View.GONE);
        if (problem != null) turnBox.addView(text(problem, GRAY, 14, false), wide(10));
        if (!sources.isEmpty()) {
            final LinearLayout sourceBox = new LinearLayout(this);
            sourceBox.setOrientation(LinearLayout.VERTICAL);
            sourceBox.setVisibility(View.GONE);
            for (Guide.Page source : sources) {
                String body = source.x.length() > 1500 ? source.x.substring(0, 1500) : source.x;
                sourceBox.addView(page(source.t, body), wide(20));
            }
            final String shown = "From " + sources.size() + " field guide page" + (sources.size() == 1 ? "" : "s") + ". ";
            final TextView toggle = text(shown + "Show them", GRAY, 14, false);
            toggle.setPadding(0, dp(12), dp(16), dp(12));
            toggle.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    boolean open = sourceBox.getVisibility() != View.VISIBLE;
                    sourceBox.setVisibility(open ? View.VISIBLE : View.GONE);
                    toggle.setText(shown + (open ? "Hide them" : "Show them"));
                }
            });
            turnBox.addView(toggle, fit(12));
            turnBox.addView(sourceBox, wide(0));
        }

        turn.a = answerText;
        history.add(turn);
        busy = false;
        setAskEnabled(true);
        scrollDown();
        if (brain != null && !brain.ready && modelFile().length() == MODEL_SIZE) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    startBrain();
                }
            }).start();
        }
    }

    @Override
    protected void onDestroy() {
        if (isFinishing() && brain != null && !downloading) {
            brain.close();
            brain = null;
        }
        super.onDestroy();
    }
}
