# --- Build stage ---
FROM golang:1.24-alpine AS builder

WORKDIR /app

# Install goose for migrations (pinned — v3.25+ requires Go 1.25+)
RUN go install github.com/pressly/goose/v3/cmd/goose@v3.24.1

COPY go.mod go.sum ./
RUN go mod download

COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /app/server .

# --- Runtime stage ---
FROM alpine:3.19

RUN apk --no-cache add ca-certificates

WORKDIR /app

COPY --from=builder /app/server .
COPY --from=builder /go/bin/goose /usr/local/bin/goose
COPY database/migrations ./database/migrations

# Run migrations then start server
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

EXPOSE 8080

ENTRYPOINT ["./entrypoint.sh"]
