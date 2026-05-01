fn main() -> Result<(), Box<dyn std::error::Error>> {
    tonic_build::configure()
        .build_server(false) // defenders are gRPC clients
        .compile(
            &["../proto/telemetry.proto"],
            &["../proto"],
        )?;
    Ok(())
}
