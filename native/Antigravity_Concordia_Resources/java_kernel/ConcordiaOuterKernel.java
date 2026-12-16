import java.lang.foreign.*;
import java.lang.invoke.MethodHandle;
import java.nio.file.Path;

/** Requires JDK 22+ (FFM API is final; run with --enable-native-access=ALL-UNNAMED, no preview flags). */
public class ConcordiaOuterKernel {
    public static void main(String[] args) throws Throwable {
        Path libPath = Path.of(args.length > 0 ? args[0] : "../rust_core/target/release/libconcordia_rs.so");
        try (Arena arena = Arena.ofConfined()) {
            SymbolLookup lib = SymbolLookup.libraryLookup(libPath, arena);
            MethodHandle fn = Linker.nativeLinker().downcallHandle(
                lib.find("concordia_process_slot").orElseThrow(),
                FunctionDescriptor.of(
                    ValueLayout.JAVA_BYTE, ValueLayout.JAVA_LONG, ValueLayout.JAVA_INT,
                    ValueLayout.JAVA_BYTE, ValueLayout.JAVA_BYTE, ValueLayout.JAVA_BYTE, ValueLayout.ADDRESS
                )
            );
            MemorySegment reg = arena.allocate(64, 64);
            byte tau = (byte) fn.invokeExact(0xCAFE_BABE_1337_0001L, 0x02, (byte) 2, (byte) 1, (byte) 3, reg);
            System.out.printf("Java FFM -> slot=%d m61=%d belnap=%d tau=%d%n",
                reg.get(ValueLayout.JAVA_LONG, 0), reg.get(ValueLayout.JAVA_LONG, 16),
                reg.get(ValueLayout.JAVA_BYTE, 33), tau);
            if (tau != 2) { System.err.println("FAIL: tau != Exact"); System.exit(1); }
        }
    }
}
