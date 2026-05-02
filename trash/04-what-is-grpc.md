# What Is gRPC? (Beginner Version)

## 1) Problem gRPC Solves

Services need to talk to each other over the network.

You want:

- A strict contract between sender and receiver
- Efficient binary payloads
- Generated client/server code

gRPC gives you that.

## 2) Core Pieces

- Protobuf (.proto): schema/contract definition
- Message: typed payload structure
- Service: methods available over RPC
- Stub/client: generated code used to call service

## 3) How It Works in This Repo

Flow:

1. proto/telemetry.proto defines alert message and service contract.
2. defender/build.rs runs tonic-build to generate Rust client types.
3. defender creates a TelemetryServiceClient.
4. defender streams AlertEvent messages to orchestrator.

In plain English: the defender sends strongly-typed alerts to a collector service over gRPC.

## 4) Why Use gRPC Instead of Plain JSON HTTP

Benefits:

- Strong typing from shared schema
- Smaller/faster binary messages
- Easy generation of client/server code
- Better fit for service-to-service communication

Tradeoff:

- Harder to inspect manually than plain JSON endpoints

## 5) Streaming Concept Used Here

Your defender uses client streaming style:

- App creates a channel of AlertEvent values
- Channel is wrapped as stream
- gRPC call consumes stream continuously

This is good when events happen over time.

## 6) Terms to Explain in an Interview

- RPC: calling a function on another service over network.
- Protobuf: typed schema language for messages/services.
- Stub: generated client/server helper code.
- Streaming RPC: many messages over one RPC call.

## 7) Simple Analogy

- REST JSON: sending freeform forms.
- gRPC + protobuf: sending structured forms with strict fields and types.

Both are valid; choose based on needs.
