"use client";

import { FormEvent, useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  createProfile,
  getProfile,
  type ProfilePayload,
  type ProfileResponse,
  updateProfile,
} from "@/lib/profile-api";

const DEFAULT_PRIVACY = {
  profile_visible: true,
  show_contact: false,
  show_dob: false,
  show_nationality: true,
};

export function ProfileForm() {
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [name, setName] = useState("");
  const [nationality, setNationality] = useState("");
  const [country, setCountry] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [dob, setDob] = useState("");
  const [address, setAddress] = useState("");
  const [goals, setGoals] = useState("");
  const [privacy, setPrivacy] = useState(DEFAULT_PRIVACY);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        await getSession();
        const loaded = await getProfile();
        if (!active) {
          return;
        }
        setProfile(loaded);
        setName(loaded.name ?? "");
        setNationality(loaded.nationality ?? "");
        setCountry(loaded.country ?? "");
        setEmail(loaded.contact?.email ?? "");
        setPhone(loaded.contact?.phone ?? "");
        setDob(loaded.dob ?? "");
        setAddress(loaded.address ?? "");
        setGoals(loaded.educational_goals ?? "");
        setPrivacy(loaded.privacy_settings ?? DEFAULT_PRIVACY);
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "Could not load profile.");
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    setMessage(null);
    const payload: ProfilePayload = {
      name: name || null,
      nationality: nationality || null,
      country: country || null,
      contact:
        email || phone
          ? {
              email: email || null,
              phone: phone || null,
              preferred_method: email ? "email" : "phone",
            }
          : null,
      dob: dob || null,
      address: address || null,
      educational_goals: goals || null,
      privacy_settings: privacy,
    };
    try {
      const saved =
        profile === null
          ? await createProfile(payload)
          : await updateProfile(payload);
      setProfile(saved);
      setMessage("Profile saved.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save profile.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="space-y-5" onSubmit={submit}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <label className="block text-sm font-medium">
          Full name
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium">
          Nationality
          <input
            value={nationality}
            onChange={(event) => setNationality(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium">
          Country
          <input
            value={country}
            onChange={(event) => setCountry(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium">
          Date of birth
          <input
            type="date"
            value={dob}
            onChange={(event) => setDob(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium">
          Contact email
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium">
          Phone
          <input
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
      </div>
      <label className="block text-sm font-medium">
        Address
        <input
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
        />
      </label>
      <label className="block text-sm font-medium">
        Educational goals
        <textarea
          value={goals}
          onChange={(event) => setGoals(event.target.value)}
          className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
        />
      </label>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Privacy settings</legend>
        {(
          [
            ["profile_visible", "Profile visible"],
            ["show_contact", "Show contact"],
            ["show_dob", "Show date of birth"],
            ["show_nationality", "Show nationality"],
          ] as const
        ).map(([key, label]) => (
          <label key={key} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={privacy[key]}
              onChange={(event) =>
                setPrivacy({ ...privacy, [key]: event.target.checked })
              }
            />
            {label}
          </label>
        ))}
      </fieldset>
      <button
        type="submit"
        disabled={pending}
        className="rounded-md bg-slate-900 px-4 py-2 text-white disabled:opacity-60"
      >
        {pending ? "Saving..." : "Save profile"}
      </button>
      {profile ? (
        <p role="status" className="text-sm">
          Profile completion: {profile.completion.percentage}%
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {message ? (
        <p role="status" className="text-sm text-green-700">
          {message}
        </p>
      ) : null}
    </form>
  );
}
