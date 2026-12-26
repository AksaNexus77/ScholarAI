"use client";

import { FormEvent, useEffect, useState } from "react";

import { getSession } from "@/lib/auth-api";
import {
  createExperience,
  createSkill,
  listExperiences,
  listSkills,
  type Experience,
  type Skill,
} from "@/lib/professional-api";

export function ProfessionalRecords() {
  const [experiences, setExperiences] = useState<Experience[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [kind, setKind] = useState<Experience["kind"]>("work");
  const [title, setTitle] = useState("");
  const [organisation, setOrganisation] = useState("");
  const [skill, setSkill] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      await getSession();
      setExperiences(await listExperiences());
      setSkills(await listSkills());
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load records.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function addExperience(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await createExperience({
        kind,
        title,
        organisation: organisation || null,
        start_date: null,
        end_date: null,
        detail: null,
        responsibilities: [],
        achievements: [],
        document_id: null,
      });
      setTitle("");
      setOrganisation("");
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not add experience.");
    }
  }

  async function addSkill(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await createSkill(skill);
      setSkill("");
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not add skill.");
    }
  }

  return (
    <div className="space-y-6">
      <form className="space-y-3" onSubmit={addExperience}>
        <select
          aria-label="Experience kind"
          value={kind}
          onChange={(event) => setKind(event.target.value as Experience["kind"])}
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        >
          <option value="work">Work</option>
          <option value="internship">Internship</option>
          <option value="project">Project</option>
          <option value="leadership">Leadership</option>
          <option value="volunteer">Volunteer</option>
          <option value="publication">Publication</option>
          <option value="award">Award</option>
          <option value="other">Other</option>
        </select>
        <input
          aria-label="Experience title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Title"
          required
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <input
          aria-label="Organisation"
          value={organisation}
          onChange={(event) => setOrganisation(event.target.value)}
          placeholder="Organisation"
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <button type="submit" className="rounded-md bg-slate-900 px-4 py-2 text-white">
          Add experience
        </button>
      </form>
      <form className="flex gap-2" onSubmit={addSkill}>
        <input
          aria-label="Skill"
          value={skill}
          onChange={(event) => setSkill(event.target.value)}
          required
          className="flex-1 rounded-md border border-slate-300 px-3 py-2"
        />
        <button type="submit" className="rounded-md border px-4">
          Add skill
        </button>
      </form>
      <section>
        <h2 className="text-lg font-semibold">Experiences</h2>
        {experiences.map((experience) => (
          <p key={experience.id}>
            {experience.title} — {experience.organisation ?? experience.kind}
          </p>
        ))}
      </section>
      <section>
        <h2 className="text-lg font-semibold">Skills</h2>
        {skills.map((item) => (
          <p key={item.id}>{item.name}</p>
        ))}
      </section>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}
