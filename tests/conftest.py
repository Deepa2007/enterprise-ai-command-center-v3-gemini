import os, tempfile
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.gettempdir(), "enterprise_ai_v2_test.db")
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough"
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "Test-Password-123!"
os.environ["OPENAI_API_KEY"] = ""
