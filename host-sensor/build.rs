fn main() -> Result<(), Box<dyn std::error::Error>> {
    tonic_build::configure()
        .build_server(false) // host-sensor is a gRPC client
        .compile(
            &["../proto/telemetry.proto"],
            &["../proto"],
        )?;
    Ok(())
}
