// Resolve the real libraries without creating a browser or calling JavaScript.
extern bool webview_symbols_linked();
int main() { return webview_symbols_linked() ? 0 : 1; }
