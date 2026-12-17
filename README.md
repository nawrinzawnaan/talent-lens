# TalentLens: AI-Powered Resume Screening System

TalentLens is a web-based Applicant Tracking System (ATS) that helps recruiters screen resumes faster and more fairly. Candidates upload their resumes, and the system reads them (including scanned images, using OCR), compares them with the job requirements, ranks every applicant with an AI match score, and gives candidates feedback on their missing skills.

Built as my MCA major project at Kristu Jayanti University, Bengaluru.

## The problem

Recruiters often receive hundreds of resumes for a single job. Reading each one by hand is slow, tiring and inconsistent, and good candidates can be missed. TalentLens automates the first round of screening so recruiters can focus on the best-matched candidates.

## Features

**For recruiters**
- Post jobs with required skills, location and experience
- Open or close job postings
- Run AI screening to score and rank all applicants
- See matched and missing skills for each candidate
- Shortlist or reject candidates (with undo)
- View each resume in its original format (PDF, JPG or PNG)
- Dashboard with hiring statistics and a status chart
- Export the ranked applicant list to Excel (CSV)

**For candidates**
- Browse open jobs and apply with a resume
- Upload resumes as PDF, JPG or PNG
- See their AI match score, matched skills and skills to improve
- Get personalised feedback tips
- Update their resume before the recruiter decides
- Track application status (Pending, Screened, Shortlisted, Rejected)

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, Bootstrap 5, JavaScript, Chart.js |
| Backend | Python, Flask |
| Database | MySQL (via XAMPP) |
| Resume reading | pypdf (text PDFs), Tesseract OCR + Pillow (images and scanned PDFs) |
| Security | Password hashing (Werkzeug), parameterised SQL queries, role-based access |

## How the AI scoring works

Each resume gets a score out of 100:

1. **Skill match (80%):** checks whether each required skill appears in the resume, including common alternative spellings (for example, "RESTful" counts as "REST API").
2. **Text similarity (20%):** compares the words in the job description with the words in the resume using cosine similarity.

The system then lists the matched and missing skills and writes feedback for the candidate.

## Modules

1. Login and registration (recruiter and candidate roles)
2. Job management
3. Resume upload and parsing (PDF + OCR)
4. AI screening engine
5. Skill gap and feedback
6. Shortlisting, status tracking and resume update
7. Dashboard and reports

## How to run it

**Requirements:** Python 3, XAMPP (for MySQL), and Tesseract OCR installed at `C:\Program Files\Tesseract-OCR`.

1. Clone the repository:
   ```
   git clone https://github.com/nawrinzawnaan/talent-lens.git
   cd talent-lens
   ```
2. Create a virtual environment and install the packages:
   ```
   python -m venv venv
   venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```
3. Start **MySQL** in XAMPP, open phpMyAdmin, create a database named `talentlens`, and run this SQL in it:
   ```sql
   CREATE TABLE users (
       id INT AUTO_INCREMENT PRIMARY KEY,
       name VARCHAR(100) NOT NULL,
       email VARCHAR(150) NOT NULL UNIQUE,
       password_hash VARCHAR(255) NOT NULL,
       role ENUM('recruiter','candidate') NOT NULL,
       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
   );

   CREATE TABLE jobs (
       id INT AUTO_INCREMENT PRIMARY KEY,
       recruiter_id INT NOT NULL,
       title VARCHAR(150) NOT NULL,
       description TEXT,
       required_skills TEXT NOT NULL,
       location VARCHAR(100),
       experience VARCHAR(50),
       status ENUM('open','closed') DEFAULT 'open',
       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
       FOREIGN KEY (recruiter_id) REFERENCES users(id)
   );

   CREATE TABLE applications (
       id INT AUTO_INCREMENT PRIMARY KEY,
       job_id INT NOT NULL,
       candidate_id INT NOT NULL,
       resume_file VARCHAR(255) NOT NULL,
       resume_text LONGTEXT,
       score INT,
       matched_skills TEXT,
       missing_skills TEXT,
       feedback TEXT,
       status ENUM('pending','screened','shortlisted','rejected') DEFAULT 'pending',
       applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
       FOREIGN KEY (job_id) REFERENCES jobs(id),
       FOREIGN KEY (candidate_id) REFERENCES users(id)
   );
   ```
4. Run the app:
   ```
   python app.py
   ```
5. Open `http://127.0.0.1:5000` in your browser.

## Limitations and future work

- OCR works best on clear, plain text; logos, decorative fonts and blurry photos reduce accuracy.
- Skill matching is keyword-based, so it can miss skills described in very different words.
- Future ideas: semantic matching with an AI language model, email notifications for shortlisted candidates, and online deployment.

## Author

**Nawrin Zawna A N**
MCA, Kristu Jayanti University, Bengaluru
GitHub: [nawrinzawnaan](https://github.com/nawrinzawnaan)