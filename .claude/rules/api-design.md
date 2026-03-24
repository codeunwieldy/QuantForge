---
paths:
  - "src/api/**"
  - "**/routes/**"
  - "**/controllers/**"
  - "**/handlers/**"
---

# API Design Rules
- Validate all input at the handler/controller level
- Use parameterized queries — never string concatenation for SQL
- Return consistent error response formats
- Include proper HTTP status codes
- Log errors with context (request ID, user ID, endpoint)
- Never expose internal error details to clients
