/**
 * ==============================================================================
 * Gmail Reader Web App & MCP Tool (Simplified & No Auth)
 * Autonomous Job Application System
 * ==============================================================================
 *
 * Deployment Instructions in Google Apps Script (script.google.com):
 * 1. Open your Apps Script project.
 * 2. Replace the entire code with this file.
 * 3. Click "Deploy" -> "Manage deployments" -> Edit (pencil icon) -> "New version" -> Deploy.
 *    - Execute as: "Me" (<your-email>)
 *    - Who has access: "Anyone"
 * 4. Copy the Web App URL (ends with /exec).
 */

function doGet(e) {
  return handleRequest(e, "GET");
}

function doPost(e) {
  return handleRequest(e, "POST");
}

function handleRequest(e, method) {
  var params = e ? (e.parameter || {}) : {};
  var jsonRpc = null;

  if (e && e.postData && e.postData.contents) {
    try {
      jsonRpc = JSON.parse(e.postData.contents);
    } catch (err) {}
  }

  // --------------------------------------------------------------------------
  // Mode 1: Fast Direct GET Request (Browser / Python / curl)
  // Example: GET https://script.google.com/.../exec?seconds=180
  // Returns raw JSON array of emails directly. Zero JSON-RPC overhead.
  // --------------------------------------------------------------------------
  if (method === "GET" && (!jsonRpc || !jsonRpc.method)) {
    var seconds = parseInt(params.seconds || "300", 10);
    var emails = fetchRecentEmails(seconds);
    return createJsonResponse(emails);
  }

  // --------------------------------------------------------------------------
  // Mode 2: MCP JSON-RPC 2.0 (for agy and MCP clients)
  // Handles 'initialize', 'tools/list', and 'tools/call'
  // --------------------------------------------------------------------------
  var rpcMethod = (jsonRpc && jsonRpc.method) || params.method || "tools/call";
  var rpcId = (jsonRpc && jsonRpc.id) || params.id || 1;

  if (rpcMethod === "initialize") {
    return createJsonResponse({
      jsonrpc: "2.0",
      id: rpcId,
      result: {
        protocolVersion: "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "Gmail-MCP-Reader", version: "2.0.0" }
      }
    });
  }

  if (rpcMethod === "tools/list") {
    return createJsonResponse({
      jsonrpc: "2.0",
      id: rpcId,
      result: {
        tools: [
          {
            name: "get_recent_emails",
            description: "Fetches emails received within the last N seconds (default: 180) along with plain body and HTML content.",
            inputSchema: {
              type: "object",
              properties: {
                seconds: {
                  type: "integer",
                  default: 180,
                  description: "Lookback window in seconds."
                }
              }
            }
          }
        ]
      }
    });
  }

  if (rpcMethod === "tools/call") {
    var args = (jsonRpc && jsonRpc.params && jsonRpc.params.arguments) || {};
    var lookback = parseInt(args.seconds || params.seconds || "180", 10);
    var emailList = fetchRecentEmails(lookback);

    return createJsonResponse({
      jsonrpc: "2.0",
      id: rpcId,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify(emailList, null, 2)
          }
        ]
      }
    });
  }

  return createJsonResponse({
    jsonrpc: "2.0",
    id: rpcId,
    error: { code: -32601, message: "Method not found: " + rpcMethod }
  });
}

/**
 * Searches Gmail for messages received in the last N seconds.
 * Sorted newest first.
 */
function fetchRecentEmails(seconds) {
  var now = new Date().getTime();
  var cutoff = new Date(now - (seconds * 1000));
  var cutoffSeconds = Math.floor(cutoff.getTime() / 1000);

  // Search using Gmail filter 'after:' timestamp
  var query = "after:" + cutoffSeconds;
  var threads = GmailApp.search(query, 0, 10);
  var results = [];

  for (var i = 0; i < threads.length; i++) {
    var messages = threads[i].getMessages();
    for (var j = 0; j < messages.length; j++) {
      var msg = messages[j];
      var msgDate = msg.getDate();
      if (msgDate.getTime() >= cutoff.getTime()) {
        results.push({
          id: msg.getId(),
          threadId: threads[i].getId(),
          from: msg.getFrom(),
          to: msg.getTo(),
          subject: msg.getSubject(),
          date: msgDate.toISOString(),
          plainBody: msg.getPlainBody(),
          htmlBody: msg.getBody()
        });
      }
    }
  }

  // Sort newest first
  results.sort(function(a, b) {
    return new Date(b.date).getTime() - new Date(a.date).getTime();
  });

  return results;
}

function createJsonResponse(data) {
  return ContentService.createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
}
