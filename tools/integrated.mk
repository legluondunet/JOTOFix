# Included after the pinned engine Makefile. Its existing link rule uses $+.
# Keep the C++ link driver and engine library ordering.
$(EXECUTABLE): $(JOTOFIX_RUST_LIB)
LIBS += $(JOTOFIX_RUST_NATIVE_LIBS)
