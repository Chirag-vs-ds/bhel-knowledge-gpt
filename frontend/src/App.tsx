import { useState } from "react";
import { login } from "./api";
import { ChatApp } from "./components/ChatApp";

function LoginScreen({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState("engineer@bhel");
  const [password, setPassword] = useState("bhel2025");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await login(username, password);
      localStorage.setItem("bhel_token", res.access_token);
      localStorage.setItem("bhel_user", res.display_name);
      onLogin();
    } catch {
      setError("Invalid credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-screen">
      <div className="login-card">
        <h1>BHEL KnowledgeGPT</h1>
        <p>Voice · Hinglish · Enterprise RAG</p>
        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label>Username</label>
            <input value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="form-group">
            <label>Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          {error && <p className="error-text">{error}</p>}
          <button type="submit" className="btn btn-primary" disabled={loading}>
            Sign in
          </button>
        </form>
        <button type="button" className="btn btn-ghost" style={{ width: "100%", marginTop: "0.75rem" }} onClick={onLogin}>
          Continue without login
        </button>
      </div>
    </div>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(
    () =>
      !!localStorage.getItem("bhel_token") ||
      sessionStorage.getItem("bhel_skip_login") === "1"
  );

  if (!authed) {
    return (
      <LoginScreen
        onLogin={() => {
          sessionStorage.setItem("bhel_skip_login", "1");
          setAuthed(true);
        }}
      />
    );
  }

  return <ChatApp />;
}
