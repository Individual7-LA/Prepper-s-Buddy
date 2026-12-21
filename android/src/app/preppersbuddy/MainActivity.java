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
import android.widget.ProgressBar;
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
import java.util.List;
import java.util.zip.GZIPInputStream;

public class MainActivity extends Activity {
    static final int BG = Color.parseColor("#12170f");
    static final int PANEL = Color.parseColor("#1b2418");
    static final int LINE = Color.parseColor("#2e3a28");
    static final int TEXT = Color.parseColor("#e8eadf");
    static final int MUTED = Color.parseColor("#9aa58d");
    static final int ACCENT = Color.parseColor("#e0a43a");
    static final int OK = Color.parseColor("#8fc16b");
    static final int ASK_BG = Color.parseColor("#2a3624");
    static final int CARD_BG = Color.parseColor("#211f14");
    static final int URGENT_BG = Color.parseColor("#2a1712");
    static final int URGENT_LINE = Color.parseColor("#e05a3a");
    static final int URGENT_TITLE = Color.parseColor("#ff8a6a");

    static final String MODEL_FILE = "prepperbuddy-1.7b-q4_k_m.gguf";
    static final String MODEL_URL = "https://huggingface.co/individual7-la/preppers-buddy/resolve/main/prepperbuddy-1.7b-q4_k_m.gguf";
    static final long MODEL_SIZE = 1107410624L;
    static final String MODEL_SHA256 = "f1571daaa2b4bcb9c28785118ba41338078c735497c39083889a7f1b37614f67";

    static final String[] QUICK_QUESTIONS = {
        "Power is out. What do I do first?",
        "How do I stay warm with no heat?",
        "How do I make water safe to drink?",
        "What do I do in a tornado?",
        "A blizzard is coming. How do we get ready?",
        "How do I stop heavy bleeding?",
        "What goes in an emergency kit?",
        "Is food in the fridge safe after an outage?",
    };

    static Assistant assistant;
    static Brain brain;
    static boolean brainStarting;
    static boolean downloading;

    final Handler ui = new Handler(Looper.getMainLooper());
    final List<Guide.Turn> history = new ArrayList<>();
    LinearLayout chat;
    ScrollView scroll;
    TextView state;
    EditText box;
    Button askButton;
    Button newButton;
    boolean busy;
    ProgressBar downloadBar;
    TextView downloadText;
    Button downloadButton;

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

    Button button(String label, boolean primary) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setTextColor(primary ? Color.parseColor("#1a1405") : TEXT);
        if (primary) b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackground(shape(primary ? ACCENT : Color.parseColor("#232e1f"), 12, primary ? 0 : LINE));
        b.setPadding(dp(16), dp(8), dp(16), dp(8));
        b.setMinHeight(dp(44));
        b.setMinimumHeight(dp(44));
        b.setStateListAnimator(null);
        return b;
    }

    LinearLayout.LayoutParams wide(int top) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(top);
        return p;
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().setStatusBarColor(PANEL);
        getWindow().setNavigationBarColor(PANEL);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(BG);

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setBackgroundColor(PANEL);
        top.setPadding(dp(14), dp(10), dp(14), dp(10));
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        top.addView(logo, new LinearLayout.LayoutParams(dp(30), dp(30)));
        TextView name = text("Prepper's Buddy", TEXT, 18, true);
        name.setPadding(dp(10), 0, 0, 0);
        top.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        state = text("", MUTED, 13, false);
        top.addView(state);
        page.addView(top, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        chat = new LinearLayout(this);
        chat.setOrientation(LinearLayout.VERTICAL);
        chat.setPadding(dp(14), dp(12), dp(14), dp(20));
        scroll.addView(chat, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        page.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        LinearLayout bottom = new LinearLayout(this);
        bottom.setOrientation(LinearLayout.HORIZONTAL);
        bottom.setGravity(Gravity.BOTTOM);
        bottom.setBackgroundColor(PANEL);
        bottom.setPadding(dp(10), dp(8), dp(10), dp(10));
        newButton = button("New", false);
        newButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                newConversation();
            }
        });
        bottom.addView(newButton);
        box = new EditText(this);
        box.setHint("What's happening?");
        box.setHintTextColor(MUTED);
        box.setTextColor(TEXT);
        box.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        box.setBackground(shape(Color.parseColor("#10140d"), 12, LINE));
        box.setPadding(dp(12), dp(10), dp(12), dp(10));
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
        boxParams.leftMargin = dp(8);
        boxParams.rightMargin = dp(8);
        bottom.addView(box, boxParams);
        askButton = button("Ask", true);
        askButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendTyped();
            }
        });
        bottom.addView(askButton);
        page.addView(bottom, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        setContentView(page);
        showWelcome();
        setState(brain != null && brain.ready ? "Buddy AI ready" : "Guide only");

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
            Guide guide = new Guide(Guide.readPages(readAsset("pack.bin", true)));
            Safety safety = new Safety(readAsset("safety.json", false));
            assistant = new Assistant(guide, safety);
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
        ui.post(new Runnable() {
            @Override
            public void run() {
                state.setText(value);
                state.setTextColor("Buddy AI ready".equals(value) ? OK : MUTED);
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
            setState("Guide only");
        }
        brainStarting = false;
    }

    void showWelcome() {
        chat.addView(text("What's going on?", TEXT, 22, true), wide(4));
        chat.addView(text("Ask about storms, power outages, cold, water, food, first aid or getting ready. "
            + "Answers come from a field guide written from Ready.gov, FEMA, the National Weather Service, "
            + "the CDC and the Red Cross, and work with no signal.", MUTED, 15, false), wide(6));
        FlowLayout chips = new FlowLayout(this, dp(8));
        for (final String question : QUICK_QUESTIONS) {
            Button chip = button(question, false);
            chip.setBackground(shape(Color.parseColor("#232e1f"), 18, LINE));
            chip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
            chip.setMinHeight(dp(38));
            chip.setMinimumHeight(dp(38));
            chip.setPadding(dp(12), dp(6), dp(12), dp(6));
            chip.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    ask(question);
                }
            });
            chips.addView(chip);
        }
        chat.addView(chips, wide(12));
        if (modelFile().length() != MODEL_SIZE) chat.addView(setupPanel(), wide(14));
        chat.addView(text("In an emergency call 911 if you can. Prepper's Buddy is not a doctor and can be wrong.", MUTED, 12, false), wide(12));
    }

    View setupPanel() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackground(shape(PANEL, 14, LINE));
        panel.setPadding(dp(16), dp(14), dp(16), dp(14));
        panel.addView(text("Get Buddy AI", ACCENT, 16, true));
        String note = "Buddy AI writes answers for your exact situation. It's a one-time 1.1 GB download (Wi-Fi is best), "
            + "then it runs on this phone with no signal. Until then, answers come straight from the guide.";
        ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
        ((ActivityManager) getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(memory);
        if (memory.totalMem < 3500L * 1024 * 1024) note += " This phone has less than 4 GB of memory, so Buddy AI may not run on it.";
        panel.addView(text(note, MUTED, 14, false), wide(6));
        downloadBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        downloadBar.setMax(1000);
        downloadBar.setVisibility(View.GONE);
        panel.addView(downloadBar, wide(10));
        downloadText = text("", MUTED, 12, false);
        downloadText.setVisibility(View.GONE);
        panel.addView(downloadText, wide(4));
        downloadButton = button(downloading ? "Downloading..." : "Download Buddy AI", true);
        downloadButton.setEnabled(!downloading);
        downloadButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startDownload();
            }
        });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(10);
        panel.addView(downloadButton, p);
        return panel;
    }

    void startDownload() {
        if (downloading) return;
        downloading = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        downloadButton.setEnabled(false);
        downloadButton.setText("Downloading...");
        downloadBar.setVisibility(View.VISIBLE);
        downloadText.setVisibility(View.VISIBLE);
        downloadText.setText("Starting...");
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
                        if (problem != null) {
                            downloadText.setText(problem + " Check the connection and try again. It picks up where it stopped.");
                            downloadButton.setEnabled(true);
                            downloadButton.setText("Try again");
                        } else {
                            downloadBar.setProgress(1000);
                            downloadText.setText("Done. Buddy AI is on this phone now and works with no signal.");
                            downloadButton.setVisibility(View.GONE);
                        }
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
                        downloadBar.setProgress((int) (1000 * now / MODEL_SIZE));
                        downloadText.setText((now >> 20) + " of " + (MODEL_SIZE >> 20) + " MB");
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
        chat.removeAllViews();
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
                scroll.fullScroll(View.FOCUS_DOWN);
            }
        });
    }

    View card(String title, String body, boolean urgent) {
        LinearLayout frame = new LinearLayout(this);
        frame.setOrientation(LinearLayout.HORIZONTAL);
        frame.setBackground(shape(urgent ? URGENT_BG : CARD_BG, 8, 0));
        View stripe = new View(this);
        stripe.setBackgroundColor(urgent ? URGENT_LINE : ACCENT);
        frame.addView(stripe, new LinearLayout.LayoutParams(dp(4), ViewGroup.LayoutParams.MATCH_PARENT));
        LinearLayout inside = new LinearLayout(this);
        inside.setOrientation(LinearLayout.VERTICAL);
        inside.setPadding(dp(12), dp(10), dp(12), dp(12));
        TextView head = text(title, urgent ? URGENT_TITLE : ACCENT, 15, true);
        head.setTextIsSelectable(true);
        inside.addView(head);
        TextView words = text(body, TEXT, 15, false);
        words.setTextIsSelectable(true);
        inside.addView(words, wide(6));
        frame.addView(inside, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        return frame;
    }

    void ask(final String question) {
        if (busy || assistant == null) return;
        busy = true;
        askButton.setEnabled(false);
        newButton.setEnabled(false);

        final LinearLayout turnBox = new LinearLayout(this);
        turnBox.setOrientation(LinearLayout.VERTICAL);
        chat.addView(turnBox, wide(16));
        TextView bubble = text(question, TEXT, 16, false);
        bubble.setBackground(shape(ASK_BG, 14, 0));
        bubble.setPadding(dp(13), dp(9), dp(13), dp(9));
        bubble.setTextIsSelectable(true);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bp.gravity = Gravity.END;
        bp.leftMargin = dp(48);
        turnBox.addView(bubble, bp);

        final boolean useAi = brain != null && brain.ready;
        final TextView answer = text(useAi ? "Thinking..." : "", TEXT, 16, false);
        answer.setTextIsSelectable(true);
        answer.setBackground(shape(PANEL, 14, LINE));
        answer.setPadding(dp(14), dp(11), dp(14), dp(11));
        answer.setVisibility(useAi ? View.VISIBLE : View.GONE);
        turnBox.addView(answer, wide(8));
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
                final String[] mode = {"search"};
                try {
                    assistant.ask(question, earlier, useAi ? brain : null, new Assistant.Events() {
                        @Override
                        public void card(final String title, final String body, final String kind) {
                            turn.card = title;
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    turnBox.addView(MainActivity.this.card(title, body, true), 1, wide(8));
                                    if ("refuse".equals(kind)) answer.setVisibility(View.GONE);
                                    scrollDown();
                                }
                            });
                        }

                        @Override
                        public void sources(List<Guide.Page> pages) {
                            sources.addAll(pages);
                        }

                        @Override
                        public void piece(String text) {
                            answerText.append(text);
                            final String now = answerText.toString().replace("**", "").trim();
                            ui.post(new Runnable() {
                                @Override
                                public void run() {
                                    answer.setText(now);
                                    scrollDown();
                                }
                            });
                        }

                        @Override
                        public void done(String how, String cardTitle, long ms, int dropped) {
                            mode[0] = how + ":" + ms;
                            if (cardTitle != null) turn.card = cardTitle;
                        }
                    });
                } catch (Exception e) {
                    failure = "Something went wrong while answering. The guide pages are below.";
                }
                final String problem = failure;
                ui.post(new Runnable() {
                    @Override
                    public void run() {
                        finish(turnBox, answer, answerText.toString(), mode[0], sources, problem, turn);
                    }
                });
            }
        }).start();
    }

    void finish(LinearLayout turnBox, TextView answer, String answerText, String result, List<Guide.Page> sources, String problem, Guide.Turn turn) {
        String mode = result.split(":")[0];
        long ms = result.contains(":") ? Long.parseLong(result.split(":")[1]) : 0;
        if (mode.equals("search") && turn.card == null && !sources.isEmpty()) {
            answer.setVisibility(View.GONE);
            turnBox.addView(card("Field guide: " + sources.get(0).t, sources.get(0).x, false), wide(8));
        } else if (answerText.trim().isEmpty()) {
            if (mode.equals("card")) answer.setVisibility(View.GONE);
            else answer.setText("Buddy AI had nothing to add that the guide backs up. The guide pages are below.");
        }
        String line;
        if (problem != null) line = problem;
        else if (mode.equals("card")) line = "Emergency steps from the field guide. Tell me more and I'll help with what's next.";
        else if (mode.equals("search")) line = modelFile().length() == MODEL_SIZE ? "From the field guide" : "From the field guide (Buddy AI not downloaded yet)";
        else line = String.format("Buddy AI, checked against the guide \u00b7 %.1f s", ms / 1000.0);
        turnBox.addView(text(line, MUTED, 12, false), wide(6));

        if (!sources.isEmpty()) {
            final LinearLayout sourceBox = new LinearLayout(this);
            sourceBox.setOrientation(LinearLayout.VERTICAL);
            sourceBox.setVisibility(View.GONE);
            for (Guide.Page source : sources) {
                String body = source.x.length() > 1500 ? source.x.substring(0, 1500) : source.x;
                sourceBox.addView(card("Field guide: " + source.t, body, false), wide(8));
            }
            final int count = sources.size();
            final TextView toggle = text("Show sources (" + count + ")", MUTED, 14, false);
            toggle.setPadding(0, dp(8), dp(16), dp(8));
            toggle.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    boolean open = sourceBox.getVisibility() != View.VISIBLE;
                    sourceBox.setVisibility(open ? View.VISIBLE : View.GONE);
                    toggle.setText((open ? "Hide" : "Show") + " sources (" + count + ")");
                }
            });
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            turnBox.addView(toggle, tp);
            turnBox.addView(sourceBox, wide(0));
        }

        turn.a = answerText;
        history.add(turn);
        busy = false;
        askButton.setEnabled(true);
        newButton.setEnabled(true);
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
