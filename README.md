# Melodix Virtual Classroom System

## Quick Start & Demo Setup

### 1. Database & Migrations
```bash
cd backend
PYTHONPATH=. alembic -c alembic.ini upgrade head
```

### 2. Seed Demo Data
Populates 1 teacher, 2 classrooms (`BEG101`, `INT202`), 6 students (`student1..6@melodix.app`), 3 song assignments, and demo submissions:
```bash
cd backend
PYTHONPATH=. python3 scripts/seed_classroom_demo.py
```
- **Teacher Account:** `teacher@melodix.app` / `teacher123`
- **Student Accounts:** `student1@melodix.app` .. `student6@melodix.app` / `student123`

### 3. Run Backend & Frontend
```bash
# Terminal 1: Backend
cd backend
uvicorn main:app --reload --port 8000

# Terminal 2: Frontend
cd frontend
npm run dev
```

---

## Role & Permissions Matrix

| Resource / Action | Teacher | Student | Public / Unauth |
|---|:---:|:---:|:---:|
| **Teacher Dashboard & Analytics** (`GET /teacher/dashboard`) | Owner Only | 403 Forbidden | 401 Unauthorized |
| **List Students in Classes** (`GET /teacher/students`) | Enrolled students only | 403 Forbidden | 401 Unauthorized |
| **Create / Update / Delete Classrooms** (`/teacher/classes*`) | Teacher Owner | 403 Forbidden | 401 Unauthorized |
| **Regenerate / Toggle Join Codes** (`/teacher/classes/:id/*code`) | Teacher Owner | 403 Forbidden | 401 Unauthorized |
| **Create / Delete Class Assignments** (`/teacher/assignments*`) | Teacher Owner | 403 Forbidden | 401 Unauthorized |
| **Review & Grade Submissions** (`/teacher/submissions/:id`) | Teacher Owner | 403 Forbidden | 401 Unauthorized |
| **Join Classroom by Code** (`POST /students/me/classes/join`) | N/A | Active Student | 401 Unauthorized |
| **List Enrolled Classrooms** (`GET /students/me/classes`) | N/A | Enrolled Only | 401 Unauthorized |
| **Classroom Hub (Teacher info + Classmates)** (`GET /students/me/classes/:id`) | N/A | Enrolled Only (Minimal profile) | 401 Unauthorized |
| **Submit Assignment** (`POST /students/me/assignments/:id/submit`) | N/A | Enrolled Owner | 401 Unauthorized |

*Note: Classmate lists never leak emails, grades, submission timestamps, or performance metrics.*

---

## Endpoints Summary

### Teacher Endpoints (`/teacher/*`)
- `GET /teacher/dashboard`: Real aggregated metrics (total enrolled students, needs review count, average accuracy across all active students)
- `GET /teacher/students`: Enrolled students across teacher's classrooms
- `GET /teacher/students/:id`: Detailed student profile with practice time and completed assignments
- `GET /teacher/classes`: List teacher's classes with join codes and student counts
- `POST /teacher/classes`: Create classroom with custom name, description, level, and unique join code
- `GET /teacher/classes/:id`: Classroom details with student roster and assignments
- `PATCH /teacher/classes/:id`: Rename or update class metadata
- `DELETE /teacher/classes/:id`: Remove classroom and associated assignments/roster
- `POST /teacher/classes/:id/regenerate-code`: Issue a new unique join code
- `PATCH /teacher/classes/:id/join-code`: Enable or disable code enrollment
- `POST /teacher/classes/:id/students`: Add student directly by email or username
- `DELETE /teacher/classes/:id/students/:student_id`: Remove student from classroom
- `GET /teacher/assignments`: View active assignments with submission/graded counters
- `POST /teacher/assignments`: Create class assignment linked to a song and target phase
- `DELETE /teacher/assignments/:id`: Delete assignment and student submissions
- `GET /teacher/assignments/:id/submissions`: View roster submissions for an assignment
- `PATCH /teacher/submissions/:id`: Grade submission with grade and feedback text

### Student Classroom Endpoints (`/students/me/*`)
- `POST /students/me/classes/join`: Join a classroom via join code
- `GET /students/me/classes`: List all joined classrooms with teacher name and pending assignments count
- `GET /students/me/classes/:id`: Classroom hub showing instructor contact, minimal classmate profiles, and class assignments
- `GET /students/me/assignments`: All pending and graded assignments across enrolled classes
- `POST /students/me/assignments/:id/submit`: Submit assignment attempt with accuracy & phase


This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `oxlint-tsgolint` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.
