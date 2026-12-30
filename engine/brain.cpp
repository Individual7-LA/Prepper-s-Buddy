#include "llama.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static void quiet_log(ggml_log_level, const char *, void *) {}

static void say(const char * kind, const std::string & text) {
    std::string line = kind;
    if (!text.empty()) {
        line += ' ';
        line += text;
    }
    line += '\n';
    fwrite(line.data(), 1, line.size(), stdout);
    fflush(stdout);
}

static std::string hex(const std::string & bytes) {
    static const char * digits = "0123456789abcdef";
    std::string out;
    out.reserve(bytes.size() * 2);
    for (unsigned char c : bytes) {
        out += digits[c >> 4];
        out += digits[c & 15];
    }
    return out;
}

static bool read_line(std::string & line) {
    line.clear();
    int c;
    while ((c = fgetc(stdin)) != EOF) {
        if (c == '\n') return true;
        line += (char) c;
    }
    return !line.empty();
}

static std::vector<llama_token> tokenize(const llama_vocab * vocab, const std::string & text) {
    int n = -llama_tokenize(vocab, text.data(), (int) text.size(), nullptr, 0, false, true);
    std::vector<llama_token> tokens(n > 0 ? n : 0);
    if (n > 0) {
        llama_tokenize(vocab, text.data(), (int) text.size(), tokens.data(), n, false, true);
    }
    return tokens;
}

static std::string piece(const llama_vocab * vocab, llama_token token) {
    char buf[256];
    int n = llama_token_to_piece(vocab, token, buf, sizeof(buf), 0, false);
    if (n < 0) {
        std::string big(-n, '\0');
        llama_token_to_piece(vocab, token, &big[0], -n, 0, false);
        return big;
    }
    return std::string(buf, n);
}

static size_t complete_utf8(const std::string & s) {
    size_t i = s.size();
    size_t back = 0;
    while (i > 0 && back < 4) {
        unsigned char c = s[i - 1];
        if ((c & 0xC0) == 0x80) {
            i--;
            back++;
            continue;
        }
        size_t need = (c >= 0xF0) ? 4 : (c >= 0xE0) ? 3 : (c >= 0xC0) ? 2 : 1;
        if (back + 1 >= need) return s.size();
        return i - 1;
    }
    return s.size();
}

int main(int argc, char ** argv) {
    std::string model_path;
    int threads = 4;
    int n_ctx = 2048;
    bool check_only = false;

    for (int i = 1; i < argc; i++) {
        std::string arg = argv[i];
        if (arg == "-m" && i + 1 < argc) model_path = argv[++i];
        else if (arg == "-t" && i + 1 < argc) threads = atoi(argv[++i]);
        else if (arg == "-c" && i + 1 < argc) n_ctx = atoi(argv[++i]);
        else if (arg == "--check") check_only = true;
    }

    if (check_only) {
        say("OK", "");
        return 0;
    }

    llama_log_set(quiet_log, nullptr);
    llama_backend_init();

    llama_model_params model_params = llama_model_default_params();
    llama_model * model = llama_model_load_from_file(model_path.c_str(), model_params);
    if (!model) {
        say("X", "could not load the model");
        return 1;
    }
    const llama_vocab * vocab = llama_model_get_vocab(model);

    llama_context_params ctx_params = llama_context_default_params();
    ctx_params.n_ctx = n_ctx;
    ctx_params.n_batch = 256;
    ctx_params.n_ubatch = 256;
    ctx_params.n_threads = threads;
    ctx_params.n_threads_batch = threads;
    llama_context * ctx = llama_init_from_model(model, ctx_params);
    if (!ctx) {
        say("X", "could not start the model");
        return 1;
    }

    std::vector<llama_token> start_tokens = tokenize(vocab, "<|im_start|>");
    llama_token im_start = start_tokens.size() == 1 ? start_tokens[0] : -1;

    std::vector<llama_token> cached;
    say("R", "");

    std::string line;
    while (read_line(line)) {
        if (line == "Q") break;
        int max_tokens = 0;
        long length = 0;
        if (sscanf(line.c_str(), "ASK %d %ld", &max_tokens, &length) != 2 || length < 0 || length > 1000000) {
            say("X", "bad request");
            continue;
        }
        std::string prompt(length, '\0');
        if (length > 0 && fread(&prompt[0], 1, length, stdin) != (size_t) length) break;

        std::vector<llama_token> tokens = tokenize(vocab, prompt);
        int room = n_ctx - max_tokens - 4;
        if ((int) tokens.size() > room) {
            say("X", "too long " + std::to_string(tokens.size()) + " " + std::to_string(room));
            continue;
        }
        if (tokens.empty()) {
            say("E", "0");
            continue;
        }

        size_t same = 0;
        while (same < cached.size() && same < tokens.size() && cached[same] == tokens[same]) same++;
        if (same == tokens.size()) same--;
        llama_memory_seq_rm(llama_get_memory(ctx), 0, (llama_pos) same, -1);
        cached.resize(same);

        bool failed = false;
        for (size_t at = same; at < tokens.size(); at += 256) {
            int count = (int) std::min<size_t>(256, tokens.size() - at);
            if (llama_decode(ctx, llama_batch_get_one(&tokens[at], count)) != 0) {
                failed = true;
                break;
            }
            cached.insert(cached.end(), tokens.begin() + at, tokens.begin() + at + count);
        }
        if (failed) {
            llama_memory_seq_rm(llama_get_memory(ctx), 0, 0, -1);
            cached.clear();
            say("X", "the model could not read the question");
            continue;
        }

        llama_sampler * sampler = llama_sampler_chain_init(llama_sampler_chain_default_params());
        llama_sampler_chain_add(sampler, llama_sampler_init_penalties(llama_vocab_n_tokens(vocab), 64, 1.1f, 0.0f, 0.0f));
        llama_sampler_chain_add(sampler, llama_sampler_init_top_k(40));
        llama_sampler_chain_add(sampler, llama_sampler_init_top_p(0.9f, 1));
        llama_sampler_chain_add(sampler, llama_sampler_init_min_p(0.05f, 1));
        llama_sampler_chain_add(sampler, llama_sampler_init_temp(0.3f));
        llama_sampler_chain_add(sampler, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));
        size_t from = tokens.size() > 64 ? tokens.size() - 64 : 0;
        for (size_t i = from; i < tokens.size(); i++) llama_sampler_accept(sampler, tokens[i]);

        std::string pending;
        int made = 0;
        while (made < max_tokens && (int) cached.size() < n_ctx - 1) {
            llama_token token = llama_sampler_sample(sampler, ctx, -1);
            if (llama_vocab_is_eog(vocab, token) || token == im_start) break;
            made++;
            pending += piece(vocab, token);
            size_t ready = complete_utf8(pending);
            if (ready > 0) {
                say("T", hex(pending.substr(0, ready)));
                pending.erase(0, ready);
            }
            if (llama_decode(ctx, llama_batch_get_one(&token, 1)) != 0) break;
            cached.push_back(token);
        }
        if (!pending.empty()) say("T", hex(pending));
        llama_sampler_free(sampler);
        say("E", std::to_string(made));
    }

    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}
