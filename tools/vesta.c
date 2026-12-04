// Freestanding generator for iroha_pasta. The package's upstream sync_curves.py
// swaps these whole words and field prefixes in both the module and its spec.
__attribute__((import_module("kamotsu"), import_name("read")))
extern int read_input(const char *path, int path_size, char *dest, int capacity);
__attribute__((import_module("kamotsu"), import_name("write")))
extern int write_output(const char *path, int path_size, const char *data, int size);

#define TEXT(s) (s), ((int)sizeof(s) - 1)
#define SWAP(a, b) { TEXT(a), TEXT(b) }

static const struct {
    const char *original;
    int original_size;
    const char *replacement;
    int replacement_size;
} swaps[] = {
    SWAP("Fp", "Fq"), SWAP("Fq", "Fp"),
    SWAP("Pallas", "Vesta"), SWAP("Vesta", "Pallas"),
};

// The two pinned ASCII sources are each below 9 KiB. The longest replacement
// adds one byte to a five-byte token.
static char input[65536];
static char output[2 * sizeof(input)];

static int is_word(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
           (c >= '0' && c <= '9') || c == '_';
}

static int equal_bytes(const char *a, const char *b, int size) {
    for (int i = 0; i < size; ++i) {
        if (a[i] != b[i]) return 0;
    }
    return 1;
}

static int specialize_word(char *word, int size, char *dest) {
    if (size >= 3 && word[0] == 'f' && word[2] == '_') {
        if (word[1] == 'p') word[1] = 'q';
        else if (word[1] == 'q') word[1] = 'p';
    }
    const char *text = word;
    for (unsigned int i = 0; i < sizeof(swaps) / sizeof(swaps[0]); ++i) {
        if (size == swaps[i].original_size && equal_bytes(word, swaps[i].original, size)) {
            text = swaps[i].replacement;
            size = swaps[i].replacement_size;
            break;
        }
    }
    for (int i = 0; i < size; ++i) dest[i] = text[i];
    return size;
}

static void specialize(const char *source, int source_size, const char *target, int target_size) {
    int size = read_input(source, source_size, input, sizeof(input));
    if (size < 0 || size > (int)sizeof(input)) __builtin_trap();
    int written = 0;
    for (int at = 0; at < size;) {
        if ((unsigned char)input[at] >= 128) __builtin_trap();
        if (is_word(input[at])) {
            int start = at++;
            while (at < size && is_word(input[at])) ++at;
            written += specialize_word(input + start, at - start, output + written);
        } else {
            output[written++] = input[at++];
        }
    }
    if (write_output(target, target_size, output, written) != written) __builtin_trap();
}

void generate(void) {
    specialize(TEXT("src/pallas.mkt"), TEXT("src/vesta.mkt"));
    specialize(TEXT("src/pallas.spec.mkt"), TEXT("src/vesta.spec.mkt"));
}
