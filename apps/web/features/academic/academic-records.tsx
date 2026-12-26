"use client";

import { FormEvent, useEffect, useState } from "react";

import {
  createAcademicRecord,
  deleteAcademicRecord,
  listAcademicRecords,
  type AcademicRecord,
} from "@/lib/academic-api";
import { getSession } from "@/lib/auth-api";

export function AcademicRecords() {
  const [records, setRecords] = useState<AcademicRecord[]>([]);
  const [level, setLevel] = useState<"bachelors" | "masters" | "other">("masters");
  const [institution, setInstitution] = useState("");
  const [qualification, setQualification] = useState("");
  const [major, setMajor] = useState("");
  const [gradingSystem, setGradingSystem] = useState<
    "gpa" | "percentage" | "letter" | "custom"
  >("gpa");
  const [grade, setGrade] = useState("");
  const [scale, setScale] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      await getSession();
      setRecords(await listAcademicRecords());
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load records.");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await createAcademicRecord({
        level,
        qualification: qualification || null,
        institution: institution || null,
        department: null,
        major: major || null,
        grade: grade || null,
        scale: scale || null,
        grading_system: gradingSystem,
        grade_label: null,
        year: null,
        start_date: null,
        end_date: null,
        graduation_status: "in_progress",
        achievements: {},
        is_current: true,
      });
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save record.");
    }
  }

  async function remove(id: string) {
    try {
      await deleteAcademicRecord(id);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not delete record.");
    }
  }

  return (
    <div className="space-y-6">
      <form className="space-y-4" onSubmit={submit}>
        <label className="block text-sm font-medium">
          Degree level
          <select
            value={level}
            onChange={(event) =>
              setLevel(event.target.value as "bachelors" | "masters" | "other")
            }
            className="mt-2 w-full rounded-md border border-slate-300 px-3 py-2"
          >
            <option value="bachelors">Bachelors</option>
            <option value="masters">Masters</option>
            <option value="other">Other</option>
          </select>
        </label>
        <input
          aria-label="Qualification"
          value={qualification}
          onChange={(event) => setQualification(event.target.value)}
          placeholder="Qualification"
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <input
          aria-label="Institution"
          value={institution}
          onChange={(event) => setInstitution(event.target.value)}
          placeholder="Institution"
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <input
          aria-label="Major"
          value={major}
          onChange={(event) => setMajor(event.target.value)}
          placeholder="Major"
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        />
        <select
          aria-label="Grading system"
          value={gradingSystem}
          onChange={(event) =>
            setGradingSystem(
              event.target.value as "gpa" | "percentage" | "letter" | "custom",
            )
          }
          className="w-full rounded-md border border-slate-300 px-3 py-2"
        >
          <option value="gpa">GPA</option>
          <option value="percentage">Percentage</option>
          <option value="letter">Letter grade</option>
          <option value="custom">Custom</option>
        </select>
        <div className="grid grid-cols-2 gap-3">
          <input
            aria-label="Grade"
            value={grade}
            onChange={(event) => setGrade(event.target.value)}
            placeholder="Grade"
            className="rounded-md border border-slate-300 px-3 py-2"
          />
          <input
            aria-label="Scale"
            value={scale}
            onChange={(event) => setScale(event.target.value)}
            placeholder="Scale"
            className="rounded-md border border-slate-300 px-3 py-2"
          />
        </div>
        <button type="submit" className="rounded-md bg-slate-900 px-4 py-2 text-white">
          Add record
        </button>
      </form>
      {records.map((record) => (
        <div key={record.id} className="rounded-md border p-4">
          <p>
            {record.qualification ?? record.level} — {record.institution ?? "Institution"}
          </p>
          <button
            type="button"
            onClick={() => void remove(record.id)}
            className="text-sm text-red-700"
          >
            Delete
          </button>
        </div>
      ))}
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}
