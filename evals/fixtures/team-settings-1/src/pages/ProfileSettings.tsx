import { useState } from "react";
import "./settings.css";

export function ProfileSettings({ user, onSave }: { user: { name: string; email: string }; onSave: (u: { name: string }) => void }) {
  const [name, setName] = useState(user.name);
  return (
    <main className="settings">
      <h1>Profile</h1>
      <label className="field">Name<input value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label className="field">Email<input value={user.email} disabled /></label>
      <button className="btn btn--primary" onClick={() => onSave({ name })}>Save</button>
    </main>
  );
}
