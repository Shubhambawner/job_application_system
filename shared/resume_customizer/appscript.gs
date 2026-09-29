/**
 * Google Apps Script Web App & MCP Server for Resume Bracket Customization
 * 
 * Re-uses the exact Google Docs customization interface from the Claude resume-bracket-tailor skill:
 * - list_documents: Lists templates ("BE template", "FullStack template", "GenAI template", "workdoc") and tailored docs
 * - get_document_contents: Fetches text content of specified documents
 * - copy_template_replace_text_bulk: Copies a template and applies all bracket replacements in ONE call
 * - replace_text_bulk: Batched edits on an existing doc
 * - Returns direct PDF download links: https://docs.google.com/document/d/{ID}/export?format=pdf
 * 
 * Deployment Instructions:
 * 1. Go to https://script.google.com/ and create a new project named "ResumeCustomizerService".
 * 2. Paste this entire code into `Code.gs`.
 * 3. Deploy -> New deployment -> Web app:
 *    - Execute as: "Me"
 *    - Who has access: "Anyone" (Security is enforced via AUTH_TOKEN).
 * 4. Authorize Drive and Docs permissions.
 * 5. Copy the Deployment ID into your .env file:
 *    RESUME_CUSTOMIZER_DEPLOYMENT_ID="<DEPLOYMENT_ID>"
 */

// Secret security token
var AUTH_TOKEN = PropertiesService.getScriptProperties().getProperty("AUTH_TOKEN") || "YOUR_AUTH_TOKEN";

// Master read-only templates that must NEVER be modified directly
var LOCKED_TEMPLATES = ["BE template", "FullStack template", "GenAI template", "workdoc"];

function authorizeRequest(e, payload) {
  var token = (e && e.parameter && e.parameter.token) || "";
  if (!token && payload && payload.token) {
    token = payload.token;
  }
  if (!token && e && e.postData && e.postData.contents) {
    try {
      var parsed = JSON.parse(e.postData.contents);
      token = parsed.token || "";
    } catch (err) {}
  }
  return token === AUTH_TOKEN;
}

function createJsonResponse(data, statusCode) {
  return ContentService.createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  if (!authorizeRequest(e)) {
    return createJsonResponse({ status: "error", message: "Unauthorized: Invalid or missing token" }, 401);
  }

  var action = (e && e.parameter && e.parameter.action) || "status";

  if (action === "status") {
    return createJsonResponse({
      status: "ok",
      service: "ResumeCustomizerService",
      user: Session.getActiveUser().getEmail(),
      timestamp: new Date().toISOString()
    });
  }

  if (action === "list_documents") {
    return createJsonResponse({
      status: "success",
      documents: listDocumentsInternal()
    });
  }

  return createJsonResponse({ status: "error", message: "Unknown action: " + action });
}

function doPost(e) {
  var rawContents = (e && e.postData && e.postData.contents) || "{}";
  var request = {};
  try {
    request = JSON.parse(rawContents);
  } catch (err) {
    return createJsonResponse({ status: "error", message: "Invalid JSON body" }, 400);
  }

  if (!authorizeRequest(e, request)) {
    return createJsonResponse({ status: "error", message: "Unauthorized: Invalid or missing token" }, 401);
  }

  // Support both REST payload { action: "..." } and MCP JSON-RPC { method: "tools/call", params: { name: "..." } }
  var action = request.action;
  var params = request.params || request;

  if (request.method === "initialize") {
    return createJsonResponse({
      jsonrpc: "2.0",
      id: request.id,
      result: {
        protocolVersion: "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "resume-customizer-mcp", version: "7.0.0" }
      }
    });
  }

  if (request.method === "tools/list") {
    return createJsonResponse({
      jsonrpc: "2.0",
      id: request.id,
      result: {
        tools: [
          { name: "list_documents", description: "List available templates and tailored resume Google Docs." },
          { name: "get_document_contents", description: "Fetch text content of specified Google Docs." },
          { name: "copy_template_replace_text_bulk", description: "Copy template and replace bracket text in one call." },
          { name: "replace_text_bulk", description: "Batched find-and-replace in an existing Google Doc." }
        ]
      }
    });
  }

  if (request.method === "tools/call") {
    action = params.name;
    params = params.arguments || {};
  }

  try {
    if (action === "list_documents") {
      var docs = listDocumentsInternal();
      return createJsonResponse({ status: "success", documents: docs });
    }

    if (action === "get_document_contents") {
      var docNames = params.documents || [{ name: params.name }];
      var results = [];
      for (var i = 0; i < docNames.length; i++) {
        var name = typeof docNames[i] === "string" ? docNames[i] : docNames[i].name;
        var content = getDocumentContentByName(name);
        results.push({ name: name, contents: content });
      }
      return createJsonResponse({ status: "success", documents: results });
    }

    if (action === "copy_template_replace_text_bulk") {
      var source = params.source;
      var target = params.target;
      var replacements = params.replacements || [];

      if (!source || !target) {
        return createJsonResponse({ status: "error", message: "source and target are required" }, 400);
      }

      // Check collision
      var existing = findFileByName(target);
      if (existing) {
        return createJsonResponse({
          status: "error",
          code: "COLLISION",
          message: "Target document already exists: " + target,
          existing_id: existing.getId(),
          last_updated_at: existing.getLastUpdated().toISOString()
        }, 409);
      }

      // Find source template
      var templateFile = findFileByName(source);
      if (!templateFile) {
        return createJsonResponse({ status: "error", message: "Source template not found in Google Drive: " + source }, 404);
      }

      // Make a fresh copy
      var newFile = templateFile.makeCopy(target);
      var newDocId = newFile.getId();
      var doc = DocumentApp.openById(newDocId);
      var body = doc.getBody();

      var appliedList = [];
      for (var r = 0; r < replacements.length; r++) {
        var findStr = replacements[r].find;
        var repStr = replacements[r].replace;
        if (!findStr) continue;

        // Escape regex special chars for exact literal replacement
        var escaped = findStr.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        var foundElement = body.findText(escaped);
        if (foundElement) {
          body.replaceText(escaped, repStr);
          appliedList.push({ find: findStr, applied: true });
        } else {
          appliedList.push({ find: findStr, applied: false });
        }
      }

      doc.saveAndClose();

      // Export direct PDF link and base64 blob
      var pdfBlob = DriveApp.getFileById(newDocId).getAs("application/pdf");
      var pdfBase64 = Utilities.base64Encode(pdfBlob.getBytes());
      var pdfUrl = "https://docs.google.com/document/d/" + newDocId + "/export?format=pdf";
      var editUrl = "https://docs.google.com/document/d/" + newDocId + "/edit";

      return createJsonResponse({
        status: "success",
        doc_id: newDocId,
        doc_name: target,
        edit_url: editUrl,
        pdf_url: pdfUrl,
        pdf_base64: pdfBase64,
        replacements_applied: appliedList
      });
    }

    if (action === "replace_text_bulk") {
      var targetDoc = params.target;
      var file = findFileByName(targetDoc);
      if (!file) {
        return createJsonResponse({ status: "error", message: "Target document not found: " + targetDoc }, 404);
      }

      var doc = DocumentApp.openById(file.getId());
      var body = doc.getBody();
      var appliedList = [];
      var replacements = params.replacements || [];

      for (var r = 0; r < replacements.length; r++) {
        var findStr = replacements[r].find;
        var repStr = replacements[r].replace;
        var escaped = findStr.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        var foundElement = body.findText(escaped);
        if (foundElement) {
          body.replaceText(escaped, repStr);
          appliedList.push({ find: findStr, applied: true });
        } else {
          appliedList.push({ find: findStr, applied: false });
        }
      }

      doc.saveAndClose();
      return createJsonResponse({ status: "success", replacements_applied: appliedList });
    }

    return createJsonResponse({ status: "error", message: "Unknown action: " + action }, 400);

  } catch (err) {
    return createJsonResponse({ status: "error", message: err.toString() }, 500);
  }
}

function findFileByName(name) {
  var files = DriveApp.getFilesByName(name);
  if (files.hasNext()) {
    return files.next();
  }
  return null;
}

function listDocumentsInternal() {
  var results = [];
  // 1. Templates
  for (var i = 0; i < LOCKED_TEMPLATES.length; i++) {
    var f = findFileByName(LOCKED_TEMPLATES[i]);
    if (f) {
      results.push({
        name: LOCKED_TEMPLATES[i],
        id: f.getId(),
        created_at: f.getDateCreated().toISOString(),
        last_updated_at: f.getLastUpdated().toISOString(),
        is_template: true
      });
    }
  }
  // 2. Tailored Docs matching Shubham_Bawner_*
  var searchFiles = DriveApp.searchFiles("title contains 'Shubham_Bawner_' and mimeType = 'application/vnd.google-apps.document' and trashed = false");
  while (searchFiles.hasNext() && results.length < 50) {
    var file = searchFiles.next();
    results.push({
      name: file.getName(),
      id: file.getId(),
      created_at: file.getDateCreated().toISOString(),
      last_updated_at: file.getLastUpdated().toISOString(),
      is_template: false
    });
  }
  return results;
}

function getDocumentContentByName(name) {
  var file = findFileByName(name);
  if (!file) return "";
  var doc = DocumentApp.openById(file.getId());
  return doc.getBody().getText();
}
