package app.preppersbuddy;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharsetDecoder;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.List;

public final class Brain {
    public interface Pieces {
        void piece(String text);
    }

    private Process process;
    private OutputStream input;
    private BufferedReader output;
    public boolean ready;
    public String error;
    public int lastCount = -1;
    public String lastError;

    public Brain(String program, String model, int threads) {
        try {
            ProcessBuilder builder = new ProcessBuilder(program, "-m", model, "-t", String.valueOf(threads), "-c", "2048");
            builder.redirectErrorStream(false);
            process = builder.start();
            input = process.getOutputStream();
            output = new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8));
            final Process running = process;
            new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        byte[] skip = new byte[4096];
                        while (running.getErrorStream().read(skip) >= 0) { }
                    } catch (Exception ignored) {
                    }
                }
            }).start();
            String first = output.readLine();
            if ("R".equals(first)) {
                ready = true;
            } else {
                error = first != null && first.startsWith("X ") ? first.substring(2) : "The AI didn't start.";
            }
        } catch (Exception e) {
            error = String.valueOf(e.getMessage());
        }
    }

    public static String promptText(List<String[]> messages) {
        StringBuilder text = new StringBuilder();
        for (String[] m : messages) {
            text.append("<|im_start|>").append(m[0]).append('\n').append(m[1]).append("<|im_end|>\n");
        }
        text.append("<|im_start|>assistant\n");
        return text.toString();
    }

    public synchronized void stream(List<String[]> messages, int maxTokens, Pieces pieces) throws Exception {
        byte[] prompt = promptText(messages).getBytes(StandardCharsets.UTF_8);
        input.write(("ASK " + maxTokens + " " + prompt.length + "\n").getBytes(StandardCharsets.UTF_8));
        input.write(prompt);
        input.flush();
        CharsetDecoder decoder = StandardCharsets.UTF_8.newDecoder()
            .onMalformedInput(CodingErrorAction.REPLACE)
            .onUnmappableCharacter(CodingErrorAction.REPLACE);
        ByteArrayOutputStream pending = new ByteArrayOutputStream();
        lastCount = -1;
        lastError = null;
        while (true) {
            String line = output.readLine();
            if (line == null) {
                ready = false;
                break;
            }
            if (line.startsWith("T ")) {
                String hex = line.substring(2);
                for (int i = 0; i + 1 < hex.length(); i += 2) {
                    pending.write(Integer.parseInt(hex.substring(i, i + 2), 16));
                }
                byte[] bytes = pending.toByteArray();
                ByteBuffer in = ByteBuffer.wrap(bytes);
                CharBuffer out = CharBuffer.allocate(bytes.length + 4);
                decoder.decode(in, out, false);
                pending.reset();
                pending.write(bytes, in.position(), bytes.length - in.position());
                out.flip();
                if (out.length() > 0) pieces.piece(out.toString());
            } else if (line.startsWith("E")) {
                try {
                    lastCount = Integer.parseInt(line.substring(1).trim());
                } catch (NumberFormatException e) {
                    lastCount = 0;
                }
                break;
            } else if (line.startsWith("X")) {
                lastError = line.length() > 2 ? line.substring(2) : "stopped";
                break;
            }
        }
    }

    public void close() {
        try {
            input.write("Q\n".getBytes(StandardCharsets.UTF_8));
            input.flush();
        } catch (Exception ignored) {
        }
        if (process != null) process.destroy();
    }

    public static boolean canRun(String program) {
        try {
            Process check = new ProcessBuilder(program, "--check").start();
            BufferedReader reader = new BufferedReader(new InputStreamReader(check.getInputStream(), StandardCharsets.UTF_8));
            String line = reader.readLine();
            return check.waitFor() == 0 && "OK".equals(line);
        } catch (Exception e) {
            return false;
        }
    }

    public static boolean exists(String path) {
        return new File(path).exists();
    }
}
