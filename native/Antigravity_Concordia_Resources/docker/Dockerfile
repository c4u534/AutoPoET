FROM rust:1.82-bookworm AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential python3 python3-dev python3-pip \
    && rm -rf /var/lib/apt/lists/* && rustup target add wasm32-unknown-unknown \
    && pip3 install --break-system-packages --no-cache-dir cython setuptools
WORKDIR /build
COPY c_core/ ./c_core/
COPY rust_core/ ./rust_core/
COPY cython_ext/ ./cython_ext/
WORKDIR /build/rust_core
RUN cargo build --release && cargo build --release --target wasm32-unknown-unknown
WORKDIR /build/cython_ext
RUN python3 setup.py build_ext --inplace

FROM eclipse-temurin:22-jdk-jammy AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip binutils \
    && rm -rf /var/lib/apt/lists/* && pip3 install --no-cache-dir jupyterlab numpy fastapi uvicorn
WORKDIR /workspace
COPY --from=builder /build/rust_core/target/release/libconcordia_rs.so /usr/local/lib/
COPY --from=builder /build/rust_core/target/wasm32-unknown-unknown/release/concordia_rs.wasm /workspace/wasm/
COPY --from=builder /build/cython_ext/concordia_cy*.so /workspace/python/
COPY c_core/ /workspace/c_core/
COPY java_kernel/ /workspace/java_kernel/
COPY scripts/ /workspace/scripts/
RUN ldconfig && javac /workspace/java_kernel/ConcordiaOuterKernel.java
ENV PYTHONPATH=/workspace/python
EXPOSE 8888
CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--allow-root", "--NotebookApp.token=''"]
