/**
 * Google Apps Script for Automated Cold Outreach Draft Generation in Gmail
 * 
 * Deployment Instructions:
 * 1. Go to https://script.google.com/ and create a new project named "GmailDraftService".
 * 2. Paste this entire code into `Code.gs`.
 * 3. Click Deploy -> New deployment.
 * 4. Select type: "Web app".
 * 5. Configuration:
 *    - Description: "Automated Gmail Draft Generation Service"
 *    - Execute as: "Me (<your_email>@gmail.com)"
 *    - Who has access: "Anyone" (Security is enforced via the AUTH_TOKEN).
 * 6. Authorize the required Gmail permissions (create drafts, fetch URLs for attachments).
 * 7. Copy the Web App URL (starts with https://script.google.com/macros/s/...) and set it in your environment:
 *    export GMAIL_DRAFT_DEPLOYMENT_URL="https://script.google.com/macros/s/<DEPLOYMENT_ID>/exec"
 */

// Secret security token matching the job application system
var AUTH_TOKEN = "YOUR_AUTH_TOKEN";

function doGet(e) {
  var token = (e && e.parameter && e.parameter.token) || "";
  if (token !== AUTH_TOKEN) {
    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: "Unauthorized: Invalid or missing token"
    })).setMimeType(ContentService.MimeType.JSON);
  }

  var action = (e && e.parameter && e.parameter.action) || "status";

  if (action === "status") {
    return ContentService.createTextOutput(JSON.stringify({
      status: "ok",
      user: Session.getActiveUser().getEmail(),
      timestamp: new Date().toISOString()
    })).setMimeType(ContentService.MimeType.JSON);
  }

  if (action === "list_drafts") {
    var limit = parseInt(e.parameter.limit || "10", 10);
    var drafts = GmailApp.getDrafts();
    var results = [];
    for (var i = 0; i < Math.min(drafts.length, limit); i++) {
      var d = drafts[i];
      var msg = d.getMessage();
      results.push({
        id: d.getId(),
        to: msg.getTo(),
        subject: msg.getSubject(),
        date: msg.getDate().toISOString()
      });
    }
    return ContentService.createTextOutput(JSON.stringify({
      status: "success",
      count: results.length,
      drafts: results
    })).setMimeType(ContentService.MimeType.JSON);
  }

  return ContentService.createTextOutput(JSON.stringify({
    status: "error",
    message: "Unknown action: " + action
  })).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  try {
    var postData = "";
    if (e && e.postData && e.postData.contents) {
      postData = e.postData.contents;
    } else {
      return ContentService.createTextOutput(JSON.stringify({
        status: "error",
        message: "Missing POST body"
      })).setMimeType(ContentService.MimeType.JSON);
    }

    var payload = JSON.parse(postData);
    var token = payload.token || (e && e.parameter && e.parameter.token) || "";

    if (token !== AUTH_TOKEN) {
      return ContentService.createTextOutput(JSON.stringify({
        status: "error",
        message: "Unauthorized: Invalid or missing token"
      })).setMimeType(ContentService.MimeType.JSON);
    }

    var action = payload.action || "create_draft";

    if (action === "create_draft") {
      var to = payload.to;
      var subject = payload.subject;
      var bodyHtml = payload.bodyHtml || payload.body_html || "";
      var bodyPlain = payload.bodyPlain || payload.body_plain || "";
      var cc = payload.cc || "";
      var bcc = payload.bcc || "";

      if (!to || !subject) {
        return ContentService.createTextOutput(JSON.stringify({
          status: "error",
          message: "Missing required fields: 'to' and 'subject' are mandatory."
        })).setMimeType(ContentService.MimeType.JSON);
      }

      // Prepare attachments if provided
      var blobs = [];
      if (payload.attachments && Array.isArray(payload.attachments)) {
        for (var i = 0; i < payload.attachments.length; i++) {
          var att = payload.attachments[i];
          if (att.url) {
            try {
              var resp = UrlFetchApp.fetch(att.url);
              var blob = resp.getBlob();
              if (att.filename) {
                blob.setName(att.filename);
              }
              blobs.push(blob);
            } catch (fetchErr) {
              Logger.log("Failed to fetch attachment URL: " + att.url + " - " + fetchErr);
            }
          } else if (att.contentBase64) {
            try {
              var decoded = Utilities.base64Decode(att.contentBase64);
              var blob = Utilities.newBlob(decoded, att.mimeType || "application/pdf", att.filename || "Resume.pdf");
              blobs.push(blob);
            } catch (decodeErr) {
              Logger.log("Failed to decode base64 attachment: " + decodeErr);
            }
          }
        }
      }

      var options = {
        htmlBody: bodyHtml
      };
      if (cc) options.cc = cc;
      if (bcc) options.bcc = bcc;
      if (blobs.length > 0) options.attachments = blobs;

      // Create draft in Gmail
      var draft = GmailApp.createDraft(to, subject, bodyPlain || "Please view the HTML version of this email.", options);

      return ContentService.createTextOutput(JSON.stringify({
        status: "success",
        draftId: draft.getId(),
        messageId: draft.getMessage().getId(),
        to: to,
        subject: subject,
        attachmentCount: blobs.length,
        createdAt: new Date().toISOString()
      })).setMimeType(ContentService.MimeType.JSON);
    }

    if (action === "delete_draft") {
      var draftId = payload.draftId || payload.draft_id;
      if (!draftId) {
        return ContentService.createTextOutput(JSON.stringify({
          status: "error",
          message: "Missing draftId"
        })).setMimeType(ContentService.MimeType.JSON);
      }
      var draft = GmailApp.getDraft(draftId);
      if (draft) {
        draft.deleteDraft();
        return ContentService.createTextOutput(JSON.stringify({
          status: "success",
          message: "Draft deleted: " + draftId
        })).setMimeType(ContentService.MimeType.JSON);
      } else {
        return ContentService.createTextOutput(JSON.stringify({
          status: "error",
          message: "Draft not found: " + draftId
        })).setMimeType(ContentService.MimeType.JSON);
      }
    }

    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: "Unsupported action: " + action
    })).setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({
      status: "error",
      message: err.toString()
    })).setMimeType(ContentService.MimeType.JSON);
  }
}
