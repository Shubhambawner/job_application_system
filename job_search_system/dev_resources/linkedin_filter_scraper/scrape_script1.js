/**
 * this scriptto  be run after going to the page for joblistings inthe  console,to  get the list of job listings in json printed back
 * the listings page: https://www.linkedin.com/jobs/search-results/?keywords=GenAI%20engineer%20OR%20backend%20engineer%20OR%20SDE2%20OR%20SDE&f_SAL=f_SA_id_227001%3A276001&start=75
 * f_SAL is for entry level jobs,
 * keywords can be changed
 * start is for pagination, in one page only 25 listings are shown, and start is index of the starting of the batch
 * 
 * script outputs in format:
 * [
  {
    "jobId": "4448939613",
    "title": "AI Engineer III",
    "company": "American Express",
    "location": "Bengaluru (Hybrid)",
    "posted": "5 days ago",
    "verified": true,
    "viewed": false,
    "saved": false,
    "easyApply": false,
    "earlyApplicant": false,
    "activelyReviewing": false,
    "alumniCount": "319",
    "logo": "https://media.licdn.com/dms/image/v2/C4D0BAQGRhsociEn4gQ/company-logo_100_100/company-logo_100_100/0/1631367875582?e=1790208000&v=beta&t=tTrkNFDVWkKacXFEK6fL-8OSeWyzDlTSdRrSEQ6i_Vo",
    "allVisibleText": [
      "AI Engineer III (Verified job) AI Engineer III",
      "American Express",
      "Bengaluru (Hybrid)",
      "319 company alumni work here",
      "Posted 5 days ago 5 days ago"
    ]
  },
  {
    "jobId": "4451526400",
    "title": "Software Engineer",
    "company": "Addepar",
    "location": "Pune District (On-site)",
    "posted": "5 days ago",
    "verified": true,
    "viewed": false,
    "saved": false,
    "easyApply": true,
    "earlyApplicant": false,
    "activelyReviewing": true,
    "alumniCount": null,
    "logo": "https://media.licdn.com/dms/image/v2/C560BAQFCyv6tjvy-Zw/company-logo_100_100/company-logo_100_100/0/1674761909215/addepar_logo?e=1790208000&v=beta&t=EWovvqh13ws7DS_tAOJ4sEMPG2vRB4KJOy6Ajxf8BlA",
    "allVisibleText": [
      "Software Engineer (Verified job) Software Engineer",
      "Addepar",
      "Pune District (On-site)",
      "Actively reviewing applicants",
      "Posted 5 days ago 5 days ago",
      "·",
      "Easy Apply"
    ]
  },...
 */


(() => {
  const cards = document.querySelectorAll(
    '[componentkey^="job-card-component-ref-"]'
  );

  const jobsById = new Map();

  cards.forEach(card => {
    const componentKey = card.getAttribute("componentkey") || "";

    const match = componentKey.match(
      /job-card-component-ref-(\d+)/
    );

    if (!match) return;

    const jobId = match[1];

    // Skip duplicate job cards
    if (jobsById.has(jobId)) return;

    const text = el =>
      el?.innerText?.replace(/\s+/g, " ").trim() || null;

    // Get all visible text elements
    const paragraphs = [...card.querySelectorAll("p")]
      .map(text)
      .filter(Boolean);

    // Title:
    // First meaningful text generally contains title
    let title = null;

    const firstP = card.querySelector("p");

    if (firstP) {
      // Prefer the first span containing the actual title
      const spans = [...firstP.querySelectorAll("span")];

      const titleSpan = spans.find(span => {
        const t = text(span);
        return (
          t &&
          !t.includes("Verified job") &&
          t.length > 2
        );
      });

      title = text(titleSpan);

      // Fallback
      if (!title) {
        title = text(firstP)
          ?.replace(/\s*\(Verified job\)\s*/g, "")
          .trim();
      }
    }

    // Remove duplicated text:
    // "Software EngineerSoftware Engineer"
    if (title) {
      const half = title.length / 2;

      if (
        Number.isInteger(half) &&
        title.slice(0, half) === title.slice(half)
      ) {
        title = title.slice(0, half);
      }
    }

    // Find company/location from visible paragraphs.
    // Usually structure:
    //
    // title
    // company
    // location
    //
    // So locate title and use following meaningful entries.
    const cleanedTexts = [...new Set(paragraphs)];

    let titleIndex = cleanedTexts.findIndex(t =>
      t.includes(title)
    );

    let company = null;
    let location = null;

    // Check for explicit company link/element inside card first
    const compEl = card.querySelector('a[href*="/company/"], [class*="job-card-container__company-name"], [class*="primary-description"]');
    if (compEl) {
      const cTxt = text(compEl);
      if (cTxt && !cTxt.includes("Verified") && cTxt.length > 1) {
        company = cTxt;
      }
    }

    if (titleIndex >= 0) {
      const candidates = cleanedTexts.slice(titleIndex + 1);

      // Filter metadata
      const useful = candidates.filter(t => {
        return !(
          /^Posted /i.test(t) ||
          /^Viewed$/i.test(t) ||
          /^Saved$/i.test(t) ||
          /^Easy Apply$/i.test(t) ||
          /^Be an early applicant$/i.test(t) ||
          /^Actively reviewing/i.test(t) ||
          /company alumni work here/i.test(t) ||
          t === "·"
        );
      });

      if (!company) company = useful[0] || null;
      location = useful[1] || null;
    }

    // Posted time
    const postedText = cleanedTexts.find(t =>
      /^Posted /i.test(t)
    );

    let posted = null;

    if (postedText) {
      // Prefer "Posted X ago"
      const match = postedText.match(
        /Posted\s+(.+?\b(?:minute|minutes|hour|hours|day|days|week|weeks|month|months)\s+ago)/i
      );

      posted = match
        ? match[1]
        : postedText.replace(/^Posted\s+/i, "");
    }

    // Status flags
    const allText = cleanedTexts.join(" | ");

    const viewed =
      /\bViewed\b/i.test(allText);

    const saved =
      /\bSaved\b/i.test(allText);

    const easyApply =
      /\bEasy Apply\b/i.test(allText);

    const earlyApplicant =
      /\bBe an early applicant\b/i.test(allText);

    const activelyReviewing =
      /\bActively reviewing applicants\b/i.test(allText);

    // Verified
    const verified =
      /\(Verified job\)/i.test(allText);

    // Logo
    const logo =
      card.querySelector("img[src*='company-logo']")?.src ||
      card.querySelector("img")?.src ||
      null;

    // Alumni count
    const alumniText = cleanedTexts.find(t =>
      /company alumni work here/i.test(t)
    );

    let alumniCount = null;

    if (alumniText) {
      const alumniMatch = alumniText.match(
        /([\d,]+)\s+company alumni/i
      );

      alumniCount = alumniMatch
        ? alumniMatch[1]
        : null;
    }

    const job = {
      jobId,
      title,
      company,
      location,
      posted,
      verified,
      viewed,
      saved,
      easyApply,
      earlyApplicant,
      activelyReviewing,
      alumniCount,
      logo,

      // Keep everything available for debugging/future extraction
      allVisibleText: cleanedTexts
    };

    jobsById.set(jobId, job);
  });

  const jobs = [...jobsById.values()];

  console.log("UNIQUE JOBS:", jobs.length);
  console.table(jobs);

  console.log(
    JSON.stringify(jobs, null, 2)
  );

  // Return jobs directly
  return jobs;
})();