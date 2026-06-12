# Skill: Supabase — Database, Auth, and RLS

Reference guide for all Supabase usage in Devtalk AI.

## Schema

All SQL migrations live in `backend/migrations/`. Use numbered files: `001_initial_schema.sql`, `002_add_documents.sql`.

### Core Tables

```sql
-- migrations/001_initial_schema.sql

-- chats
CREATE TABLE chats (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title       TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- messages
CREATE TABLE messages (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  chat_id     UUID NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
  role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
  content     TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Automatically update updated_at on chats
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER chats_updated_at
  BEFORE UPDATE ON chats
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
```

### Documents Table (Phase 2+)

```sql
CREATE TABLE documents (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  chat_id     UUID REFERENCES chats(id) ON DELETE SET NULL,
  filename    TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  mime_type   TEXT NOT NULL,
  size_bytes  INTEGER NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_chunks (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  content     TEXT NOT NULL,
  embedding   VECTOR(1536),   -- requires pgvector extension
  chunk_index INTEGER NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ON document_chunks USING ivfflat (embedding vector_cosine_ops);
```

## Row-Level Security

**RLS must be enabled on every user-data table.** Enable and apply policies in the same migration that creates the table.

```sql
-- Enable RLS
ALTER TABLE chats ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;

-- Chats: users see and modify only their own
CREATE POLICY "chats_select" ON chats FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "chats_insert" ON chats FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "chats_update" ON chats FOR UPDATE USING (auth.uid() = user_id);
CREATE POLICY "chats_delete" ON chats FOR DELETE USING (auth.uid() = user_id);

-- Messages: users see messages belonging to their chats
CREATE POLICY "messages_select" ON messages
  FOR SELECT USING (
    EXISTS (SELECT 1 FROM chats WHERE chats.id = messages.chat_id AND chats.user_id = auth.uid())
  );

CREATE POLICY "messages_insert" ON messages
  FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM chats WHERE chats.id = messages.chat_id AND chats.user_id = auth.uid())
  );
```

**Service role bypasses RLS.** The backend uses the service role key, so the service layer must still enforce `user_id` in queries — RLS is a second line of defence, not the only one.

## Python Client Usage

```python
# app/db/client.py
from supabase import create_client, Client
from app.config import settings
import functools

@functools.lru_cache(maxsize=1)
def get_supabase() -> Client:
    return create_client(str(settings.supabase_url), settings.supabase_service_role_key)
```

### Query Patterns

```python
client = get_supabase()

# SELECT with filter
result = client.table("chats").select("*").eq("user_id", user_id).order("created_at", desc=True).execute()
rows = result.data  # list[dict]

# INSERT
result = client.table("chats").insert({"user_id": user_id, "title": title}).execute()
new_row = result.data[0]

# UPDATE
client.table("chats").update({"title": new_title}).eq("id", chat_id).eq("user_id", user_id).execute()

# DELETE
client.table("chats").delete().eq("id", chat_id).execute()

# SELECT with JOIN (use select string)
result = client.table("messages").select("*, chats(user_id)").eq("chat_id", chat_id).execute()
```

Always chain `.eq("user_id", user_id)` on queries even though RLS would also enforce this — be explicit.

### Pagination

```python
# Offset-based
result = client.table("messages").select("*").eq("chat_id", chat_id).range(0, 49).execute()

# Cursor-based (preferred for large tables)
result = (
    client.table("messages")
    .select("*")
    .eq("chat_id", chat_id)
    .order("created_at", desc=False)
    .lt("created_at", cursor_timestamp)
    .limit(50)
    .execute()
)
```

## Auth Integration

Supabase Auth issues JWTs. The backend validates them with `SUPABASE_JWT_SECRET`.

```python
import jwt

payload = jwt.decode(
    token,
    settings.supabase_jwt_secret,
    algorithms=["HS256"],
    audience="authenticated",
)
user_id = payload["sub"]  # UUID string
email   = payload.get("email", "")
```

The JWT's `sub` claim is the user's UUID — this is the `user_id` used in all tables.

## Frontend Auth (SSR)

```typescript
// app/(auth)/login/page.tsx
const { data, error } = await supabase.auth.signInWithPassword({
  email,
  password,
});
// On success, Supabase sets cookies automatically via @supabase/ssr
```

## Storage (Phase 2+)

For document uploads, use Supabase Storage:

```python
# Store in a user-namespaced path to prevent enumeration
storage_path = f"documents/{user_id}/{document_id}/{filename}"
client.storage.from_("documents").upload(storage_path, file_bytes, {"content-type": mime_type})

# Generate a short-lived signed URL for download
url = client.storage.from_("documents").create_signed_url(storage_path, expires_in=300)
```

**Never use public URLs for user documents.** Always use signed URLs with short expiry.

## Migrations Workflow

```bash
# Apply a migration (Supabase CLI)
supabase db push

# Generate types from schema (if using supabase-py type generation)
supabase gen types python --local > backend/app/db/schema_types.py

# Run locally
supabase start   # starts local Postgres + Auth
supabase stop
```

## Performance Indexes

Add indexes for all `WHERE` clause columns used in frequent queries:

```sql
CREATE INDEX idx_chats_user_id ON chats(user_id);
CREATE INDEX idx_messages_chat_id ON messages(chat_id);
CREATE INDEX idx_messages_created_at ON messages(created_at);
```

Always add these in the same migration as the table creation.