/**
 * detail_scraper.js
 * Comprehensive client-side extraction script for LinkedIn Job Detail Pages.
 *
 * Extracts:
 * 1. Company Information (name, logo, profile/life URL)
 * 2. Job Core Details (id, title, location, work_type, employment_type, posted_time, applicant_count)
 * 3. Application Flow:
 *    - easyApply boolean
 *    - Clean external apply URL (unwrapping safety redirects if present)
 * 4. JRD (Job Role Description):
 *    - Full text, HTML snapshot, detected sections
 * 5. Hiring Team & Contacts:
 *    - Job posters and related people to reach out to
 *    - Profile URL, name, title/headline
 *    - Agency detection heuristics (flags if recruiter is from a staffing agency vs direct company)
 * 6. Similar Jobs Recommendations
 */

(() => {
  const normText = el => el?.innerText?.replace(/\s+/g, " ").trim() || null;

  // Produces a clean, formatting-preserving HTML snapshot of a JD container:
  // keeps structural/semantic tags (paragraphs, lists, line breaks, emphasis,
  // headings) and their text, strips everything else (LinkedIn's classes,
  // inline styles, data-* attributes, buttons, svgs, scripts) so the result
  // is safe to render as-is and still reads with the original formatting.
  // SPAN/DIV are deliberately excluded: LinkedIn wraps nearly everything in
  // them for styling, but they carry no formatting of their own, so they're
  // always unwrapped (kept in the same "strip" path as unknown tags below).
  const KEEP_TAGS = new Set(['P', 'BR', 'UL', 'OL', 'LI', 'STRONG', 'B', 'EM', 'I', 'U', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'A']);
  const sanitizeJrdHtml = (el) => {
    if (!el) return null;
    const clone = el.cloneNode(true);
    clone.querySelectorAll('script, style, button, svg, img, iframe, noscript').forEach(n => n.remove());

    const walk = (node) => {
      [...node.children].forEach(child => {
        walk(child);
        if (!KEEP_TAGS.has(child.tagName)) {
          // Unwrap unknown/structural-noise elements (including SPAN/DIV):
          // keep their children/text, drop the wrapper.
          while (child.firstChild) child.parentNode.insertBefore(child.firstChild, child);
          child.remove();
          return;
        }
        // Strip all attributes except href on anchors.
        [...child.attributes].forEach(attr => {
          if (!(child.tagName === 'A' && attr.name === 'href')) {
            child.removeAttribute(attr.name);
          }
        });
      });
    };
    walk(clone);

    const html = clone.innerHTML.trim();
    return html && html.length > 0 ? html : null;
  };

  // 1. Expand hidden/truncated job description if button exists
  try {
    const expandBtns = [...document.querySelectorAll('button, a')].filter(b => {
      const aria = (b.getAttribute('aria-label') || '').toLowerCase();
      const txt = (b.innerText || '').toLowerCase().trim();
      return (
        b.matches('[data-testid="expandable-text-button"]') ||
        aria.includes('more') ||
        txt === 'more' ||
        txt === '…more' ||
        txt === '...more' ||
        txt.endsWith('more')
      );
    });
    for (const btn of expandBtns) {
      if (btn.offsetParent !== null) {
        btn.click();
      }
    }
  } catch (e) {
    // Ignore click errors
  }

  // 2. Job ID
  let jobId = null;
  const urlMatch = window.location.href.match(/currentJobId=(\d+)/) || window.location.href.match(/\/jobs\/view\/(\d+)/);
  if (urlMatch) {
    jobId = urlMatch[1];
  }
  if (!jobId) {
    const banner = document.querySelector('[id^="JobDetails_ManageJobBanner_"]');
    if (banner) {
      const m = banner.id.match(/\d+/);
      if (m) jobId = m[0];
    }
  }

  // 3. Title
  let title = null;
  const titleSelectors = [
    'h1',
    'h2.job-details-jobs-unified-top-card__job-title',
    'div[componentkey*="jobseeker"] h1',
    'p._3519784e.e40720c3'
  ];
  for (const sel of titleSelectors) {
    const el = document.querySelector(sel);
    const t = normText(el);
    if (t && !t.includes("Activate Premium") && t.length > 2 && t.length < 150) {
      title = t.replace(/\s*\(Verified job\)\s*/g, "").trim();
      break;
    }
  }
  if (!title) {
    const docTitle = document.title.split("|")[0]?.trim();
    if (docTitle && !docTitle.toLowerCase().includes("linkedin")) {
      title = docTitle;
    }
  }

  // 4. Company Info
  let companyName = null;
  let companyUrl = null;
  let companyLogo = null;
  const companyLink = document.querySelector('a[href*="/company/"]');
  if (companyLink) {
    companyUrl = companyLink.href.split("?")[0];
    companyName = normText(companyLink) || companyLink.getAttribute("aria-label")?.replace(/^Company,?\s*/i, "")?.replace(/\.$/, "")?.trim();
  }
  const logoImg = document.querySelector('img[alt*="Company logo"], img[src*="company-logo"]');
  if (logoImg) {
    companyLogo = logoImg.src;
    if (!companyName && logoImg.alt) {
      companyName = logoImg.alt.replace(/^Company logo for,?\s*/i, "").replace(/\.$/, "").trim();
    }
  }

  // 5. Metadata: Location, Posted Time, Applicants, Workplace Type, Employment Type
  let location = null;
  let postedTime = null;
  let applicantCount = null;
  let workplaceType = "Unknown"; // On-site, Hybrid, Remote
  let employmentType = null;     // Full-time, Contract, Part-time, Internship

  const metaParagraphs = [...document.querySelectorAll('p, span')].map(normText).filter(Boolean);

  for (const t of metaParagraphs) {
    if (!location && /^[A-Z][a-zA-Z\s]+,\s*[A-Z][a-zA-Z\s]+,\s*[A-Z][a-zA-Z\s]+/.test(t) && !t.includes("Skip")) {
      location = t.split("·")[0].trim();
    }
    if (!postedTime) {
      const match = t.match(/(\d+\s+(?:minute|minutes|hour|hours|day|days|week|weeks|month|months|year|years)\s+ago)/i);
      if (match) postedTime = match[1];
    }
    if (!applicantCount) {
      const match = t.match(/([\d+]+|\bOver\s+\d+)\s+applicants?/i);
      if (match) applicantCount = match[0];
    }
  }

  const bodyText = document.body.innerText;
  if (/\bRemote\b/i.test(bodyText) && !/\bNon-Remote\b/i.test(bodyText)) {
    const remoteEl = [...document.querySelectorAll('span, a')].find(el => normText(el) === 'Remote');
    if (remoteEl) workplaceType = 'Remote';
  }
  if (/\bHybrid\b/i.test(bodyText)) {
    const hybridEl = [...document.querySelectorAll('span, a')].find(el => normText(el) === 'Hybrid');
    if (hybridEl) workplaceType = 'Hybrid';
  }
  if (/\bOn-site\b/i.test(bodyText)) {
    const onsiteEl = [...document.querySelectorAll('span, a')].find(el => normText(el) === 'On-site');
    if (onsiteEl) workplaceType = 'On-site';
  }

  if (/\bFull-time\b/i.test(bodyText)) employmentType = 'Full-time';
  else if (/\bContract\b/i.test(bodyText)) employmentType = 'Contract';
  else if (/\bPart-time\b/i.test(bodyText)) employmentType = 'Part-time';
  else if (/\bInternship\b/i.test(bodyText)) employmentType = 'Internship';

  // 6. Application Flow (Easy Apply vs External Apply Link)
  let easyApply = false;
  let rawApplyUrl = null;
  let cleanApplyUrl = null;
  let isClosed = false;

  const pageBodyText = document.body.innerText;
  if (/Not currently accepting applications|No longer accepting applications/i.test(pageBodyText)) {
    isClosed = true;
  }

  // 1. Check for LinkedIn's explicit External Apply button (topcard)
  const extApplyEl = document.querySelector('a[aria-label*="Apply on company website"], a[aria-label*="Apply on company site"]');

  // 2. Check for LinkedIn's explicit Easy Apply button (topcard)
  const easyApplyEl = document.querySelector('a[aria-label*="Easy Apply to this job"], button[aria-label*="Easy Apply to this job"], a[aria-label="Easy Apply"], button[aria-label="Easy Apply"], a[href*="/apply/?openSDUIApplyFlow=true"]');

  if (extApplyEl) {
    easyApply = false;
    rawApplyUrl = extApplyEl.href;
    try {
      const u = new URL(rawApplyUrl);
      const redirectParam = u.searchParams.get("url");
      cleanApplyUrl = redirectParam ? decodeURIComponent(redirectParam) : rawApplyUrl;
    } catch (e) {
      cleanApplyUrl = rawApplyUrl;
    }
  } else if (easyApplyEl) {
    easyApply = true;
    rawApplyUrl = easyApplyEl.getAttribute('href') || null;
    cleanApplyUrl = window.location.href.split("?")[0];
  } else {
    // Fallback: Look in the topcard / header area (above the About the Job section)
    const aboutH2 = [...document.querySelectorAll('h2, h3')].find(h => /^About the job/i.test(normText(h) || ''));
    const topArea = aboutH2 ? (aboutH2.closest('main') || aboutH2.closest('article') || document.body) : document.body;

    const candidateLinks = [...topArea.querySelectorAll('a, button')].filter(el => {
      if (aboutH2 && (el.compareDocumentPosition(aboutH2) & Node.DOCUMENT_POSITION_PRECEDING)) {
        return false;
      }
      const txt = normText(el) || '';
      return /^Apply$/i.test(txt) || /^Easy Apply$/i.test(txt);
    });

    for (const el of candidateLinks) {
      const txt = normText(el) || '';
      if (/^Easy Apply$/i.test(txt)) {
        easyApply = true;
        cleanApplyUrl = window.location.href.split("?")[0];
        break;
      } else if (/^Apply$/i.test(txt) && el.tagName === 'A' && el.href) {
        easyApply = false;
        rawApplyUrl = el.href;
        try {
          const u = new URL(rawApplyUrl);
          const redirectParam = u.searchParams.get("url");
          cleanApplyUrl = redirectParam ? decodeURIComponent(redirectParam) : rawApplyUrl;
        } catch (e) {
          cleanApplyUrl = rawApplyUrl;
        }
        break;
      }
    }
  }

  if (!cleanApplyUrl && jobId) {
    cleanApplyUrl = `https://www.linkedin.com/jobs/view/${jobId}/`;
  }

  // 7. JRD (Job Role Description)
  let jrdText = null;
  let jrdHtml = null;

  const descSelectors = [
    '.jobs-description__content',
    '[data-testid="expandable-text-box"]',
    '.show-more-less-html__markup',
    '.jobs-box__html-content',
    '#job-details',
    '[id*="AboutTheJob"]',
    '.job-details-jobs-unified-top-card__description',
    'article[class*="job-description"]'
  ];

  for (const sel of descSelectors) {
    const el = document.querySelector(sel);
    if (el) {
      const txt = normText(el);
      if (txt && txt.length > 50) {
        jrdText = txt;
        jrdHtml = sanitizeJrdHtml(el);
        break;
      }
    }
  }

  if (!jrdText) {
    const headings = [...document.querySelectorAll('h2, h3, h4')];
    const aboutHeader = headings.find(h => /^About the job/i.test(normText(h)));
    if (aboutHeader) {
      // 1. Check parent's next sibling (exact match for job_detail_page.html SDUI layout: <p> sibling with 4k+ chars)
      const parentNextSib = aboutHeader.parentElement?.nextElementSibling;
      if (parentNextSib && normText(parentNextSib)?.length > 50) {
        jrdText = normText(parentNextSib);
        jrdHtml = sanitizeJrdHtml(parentNextSib);
      } else {
        const candidateSibling = aboutHeader.nextElementSibling;
        if (candidateSibling && normText(candidateSibling)?.length > 50) {
          jrdText = normText(candidateSibling);
          jrdHtml = sanitizeJrdHtml(candidateSibling);
        } else {
          const parentContainer = aboutHeader.closest('section') || aboutHeader.closest('article') || aboutHeader.parentElement?.parentElement;
          if (parentContainer) {
            const txt = normText(parentContainer);
            if (txt && txt.length > 50) {
              jrdText = txt;
              jrdHtml = sanitizeJrdHtml(parentContainer);
            }
          }
        }
      }
    }
  }

  // 8. Hiring Team & Contacts (Strictly from 'Meet the hiring team' / 'People you can reach out to')
  const contacts = [];
  const processedProfileUrls = new Set();

  // 1. Identify bounded hiring team containers
  const hiringContainers = [];

  // A. SDUI Slot / Component (modern LinkedIn layout)
  const sduiSlots = document.querySelectorAll(
    '[data-sdui-component*="peopleWhoCanHelp"], [id^="JobDetailsPeopleWhoCanHelpSlot_"], [componentkey^="JobDetailsPeopleWhoCanHelpSlot_"]'
  );
  sduiSlots.forEach(el => hiringContainers.push(el));

  // B. Hiring Team Message Button screen context
  const hiringMsgButtons = document.querySelectorAll('a[href*="screenContext=JOB_DETAILS_HIRING_TEAM"]');
  hiringMsgButtons.forEach(btn => {
    let parent = btn.parentElement;
    for (let i = 0; i < 6; i++) {
      if (!parent || parent === document.body) break;
      if (parent.querySelector('a[href*="/in/"]')) {
        hiringContainers.push(parent);
        break;
      }
      parent = parent.parentElement;
    }
  });

  // C. Explicit Headers matching "Meet the hiring team" or "People you can reach out to"
  const headings = [...document.querySelectorAll('h1, h2, h3, h4, p, span')].filter(el => {
    const t = normText(el) || '';
    return /^(Meet the hiring team|People you can reach out to)$/i.test(t);
  });

  headings.forEach(h => {
    let parent = h.parentElement;
    for (let i = 0; i < 6; i++) {
      if (!parent || parent === document.body) break;
      // Do not expand beyond the hiring section boundary into adjacent sections
      const hasOtherSections = [...parent.querySelectorAll('h2, h3')].some(subH => 
        /About the (job|company)|Unlock hiring insights|Similar jobs|More jobs/i.test(normText(subH) || '')
      );
      if (hasOtherSections) break;

      if (parent.querySelector('a[href*="/in/"]')) {
        hiringContainers.push(parent);
        break;
      }
      parent = parent.parentElement;
    }
  });

  // D. Classic desktop selectors
  const classicEls = document.querySelectorAll('.jobs-poster, [data-view-name*="job-poster"], [data-view-name*="hiring-team"]');
  classicEls.forEach(el => hiringContainers.push(el));

  // Parse contact from an <a> profile link strictly within a verified hiring team container
  const parseHiringContact = (profileLink, containerEl) => {
    const rawHref = profileLink.getAttribute('href') || profileLink.href || '';
    if (!rawHref.includes('/in/')) return;
    const cleanUrl = rawHref.split('?')[0].replace(/\/$/, "");
    if (!cleanUrl || processedProfileUrls.has(cleanUrl)) return;
    processedProfileUrls.add(cleanUrl);

    // 1. Avatar
    const imgEl = profileLink.querySelector('img') || containerEl.querySelector('img[src*="profile-displayphoto"], img[src*="shrink"]');
    const avatarUrl = imgEl?.src || null;

    // 2. Extract paragraph/text lines inside the profile link
    // Clone link to safely strip SVGs, buttons, badges without mutating DOM
    const clone = profileLink.cloneNode(true);
    clone.querySelectorAll('svg, button, [role="img"], [aria-label*="Verified"], [aria-label*="verified"]').forEach(el => el.remove());

    let candidateNodes = [...clone.querySelectorAll('p')].map(normText).filter(Boolean);
    if (candidateNodes.length === 0) {
      // Fallback to leaf child elements if p tags are not used
      candidateNodes = [...clone.querySelectorAll('span, h3, h4, div')]
        .filter(el => el.children.length === 0)
        .map(normText)
        .filter(Boolean);
    }

    let name = null;
    let headline = null;
    let roleInJob = "job_poster";

    const degreeRegex = /^[•·\s]*(?:1st|2nd|3rd|out of network)\b/i;

    const cleanedLines = [];
    for (let line of candidateNodes) {
      line = line.replace(/^[•·\s]+/, '').trim();
      if (!line) continue;
      if (degreeRegex.test(line)) continue;
      if (['message', 'connect', 'follow', 'save'].includes(line.toLowerCase())) continue;

      if (/job poster/i.test(line)) {
        roleInJob = "job_poster";
        continue;
      }
      if (/hiring team/i.test(line)) {
        roleInJob = "hiring_team";
        continue;
      }

      if (!cleanedLines.includes(line)) {
        cleanedLines.push(line);
      }
    }

    if (cleanedLines.length > 0) {
      name = cleanedLines[0].replace(/•.*/, '').trim();
    }
    if (cleanedLines.length > 1) {
      headline = cleanedLines.slice(1).join(' | ');
    }

    // Check surrounding container text if role was placed outside the <a> tag
    const fullContainerText = normText(containerEl) || '';
    if (/job poster/i.test(fullContainerText)) {
      roleInJob = "job_poster";
    }

    // Agency detection heuristic
    const agencyKeywords = [
      /\bstaffing\b/i, /\brecruitment agency\b/i, /\bsearch partners\b/i,
      /\btalent solutions\b/i, /\bconsulting\b/i, /\bheadhunter\b/i,
      /\bhiring on behalf of\b/i, /\bsourcing for\b/i, /\brandstad\b/i,
      /\bmichael page\b/i, /\brobert walters\b/i, /\bteksystems\b/i, /\badecco\b/i
    ];
    const isAgency = agencyKeywords.some(kw => kw.test(headline || ""));

    contacts.push({
      name: name || "Unknown Recruiter",
      profileUrl: cleanUrl,
      headline: headline || null,
      avatarUrl: avatarUrl,
      roleInJob: roleInJob,
      isAgencyHeuristic: isAgency,
      agencyNameGuess: isAgency ? (headline?.match(/(?:at|@)\s*([A-Za-z0-9\s]+)/i)?.[1] || null) : null
    });
  };

  // Search profile links ONLY inside verified hiring containers
  for (const container of hiringContainers) {
    const links = container.querySelectorAll('a[href*="/in/"]');
    links.forEach(l => parseHiringContact(l, container));
  }

  // NOTE: If contacts is empty, we strictly do NOT perform any document-wide fallback.
  // It remains [] so that jobs without a hiring team stay null/unlinked.

  // 9. Similar Jobs Recommendations
  const similarJobs = [];
  const similarLinks = document.querySelectorAll('a[href*="currentJobId="], a[href*="/jobs/view/"]');
  const seenSimilar = new Set();
  similarLinks.forEach(a => {
    const m = a.href.match(/currentJobId=(\d+)/) || a.href.match(/\/jobs\/view\/(\d+)/);
    if (m && m[1] !== jobId && !seenSimilar.has(m[1])) {
      seenSimilar.add(m[1]);
      const card = a.closest('li') || a;
      similarJobs.push({
        jobId: m[1],
        url: `https://www.linkedin.com/jobs/view/${m[1]}/`,
        text: normText(card)
      });
    }
  });

  const payload = {
    jobId,
    title,
    company: {
      name: companyName,
      url: companyUrl,
      logo: companyLogo
    },
    location,
    workplaceType,
    employmentType,
    postedTime,
    applicantCount,
    application: {
      easyApply,
      isClosed,
      rawApplyUrl,
      cleanApplyUrl: cleanApplyUrl || (jobId ? `https://www.linkedin.com/jobs/view/${jobId}/` : null)
    },
    jrd: {
      text: jrdText,
      html: jrdHtml,
      hasHtml: Boolean(jrdHtml)
    },
    contacts,
    similarJobsCount: similarJobs.length,
    similarJobs: similarJobs.slice(0, 10),
    extractedAt: new Date().toISOString()
  };

  return payload;
})();
