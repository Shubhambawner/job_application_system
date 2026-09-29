// ==========================================
// CONFIGURATION
// ==========================================
// Set a strong, secure secret token here or in Script Properties:
// PropertiesService.getScriptProperties().setProperty('BEARER_TOKEN', 'your_secure_secret_here');
const BEARER_TOKEN = PropertiesService.getScriptProperties().getProperty('BEARER_TOKEN') || 'YOUR_BEARER_TOKEN';

/**
 * Main Web App Handler for POST requests
 */
function doPost(e) {
  // 1. Validate Authentication
  if (!authorizeRequest(e)) {
    return createJsonResponse({
      jsonrpc: '2.0',
      error: { code: -32001, message: 'Unauthorized: Missing or invalid Bearer token' },
      id: null
    }, 401);
  }

  // 2. Parse Incoming MCP Payload
  let request;
  try {
    request = JSON.parse(e.postData.contents);
  } catch (err) {
    return createJsonResponse({
      jsonrpc: '2.0',
      error: { code: -32700, message: 'Parse error: Invalid JSON' },
      id: null
    }, 400);
  }

  const { jsonrpc, id, method, params } = request;

  // 3. MCP Protocol Handlers
  if (method === 'initialize') {
    return createJsonResponse({
      jsonrpc: '2.0',
      id: id,
      result: {
        protocolVersion: '2024-11-05',
        capabilities: { tools: {} },
        serverInfo: { name: 'Gmail-MCP-Reader', version: '1.0.0' }
      }
    });
  }

  if (method === 'tools/list') {
    return createJsonResponse({
      jsonrpc: '2.0',
      id: id,
      result: {
        tools: [
          {
            name: 'get_recent_emails',
            description: 'Fetches emails received within the last N seconds (default: 60) along with full content, media, and attachments.',
            inputSchema: {
              type: 'object',
              properties: {
                seconds: {
                  type: 'integer',
                  default: 60,
                  description: 'Lookback window in seconds.'
                }
              }
            }
          }
        ]
      }
    });
  }

  if (method === 'tools/call') {
    if (params && params.name === 'get_recent_emails') {
      const seconds = (params.arguments && params.arguments.seconds) ? params.arguments.seconds : 60;
      const emails = fetchRecentEmails(seconds);

      return createJsonResponse({
        jsonrpc: '2.0',
        id: id,
        result: {
          content: [
            {
              type: 'text',
              text: JSON.stringify(emails, null, 2)
            }
          ]
        }
      });
    }

    return createJsonResponse({
      jsonrpc: '2.0',
      error: { code: -32601, message: `Tool non-existent: ${params ? params.name : 'Unknown'}` },
      id: id
    });
  }

  return createJsonResponse({
    jsonrpc: '2.0',
    error: { code: -32601, message: 'Method not found' },
    id: id
  });
}

/**
 * Validates the Authorization Bearer token header
 */
function authorizeRequest(e) {
  // Apps Script normalizes HTTP headers (often lowercase in path context)
  const authHeader = e.parameter.authorization || 
                     (e.headers && (e.headers['authorization'] || e.headers['Authorization']));

  if (!authHeader) return false;

  const parts = authHeader.split(' ');
  if (parts.length !== 2 || parts[0].toLowerCase() !== 'bearer') {
    return false;
  }

  return parts[1] === BEARER_TOKEN;
}

/**
 * Fetches and parses emails within the last N seconds
 */
function fetchRecentEmails(secondsLookback) {
  const now = Math.floor(Date.now() / 1000);
  const startTime = now - secondsLookback;
  
  // Gmail search query using UNIX epoch timestamp
  const query = `after:${startTime}`;
  const threads = GmailApp.search(query);
  const results = [];

  threads.forEach(thread => {
    const messages = thread.getMessages();
    
    messages.forEach(msg => {
      const msgDateEpoch = Math.floor(msg.getDate().getTime() / 1000);
      
      // Strict verification of time window
      if (msgDateEpoch >= startTime) {
        const attachments = msg.getAttachments().map(att => ({
          fileName: att.getName(),
          mimeType: att.getContentType(),
          sizeBytes: att.getSize(),
          // Encodes image/media files as Base64 data for AI handling
          base64Data: Utilities.base64Encode(att.getBytes()) 
        }));

        results.push({
          id: msg.getId(),
          threadId: thread.getId(),
          from: msg.getFrom(),
          to: msg.getTo(),
          subject: msg.getSubject(),
          date: msg.getDate().toISOString(),
          plainBody: msg.getPlainBody(),
          htmlBody: msg.getRawContent() ? msg.getBody() : '',
          attachmentsCount: attachments.length,
          attachments: attachments
        });
      }
    });
  });

  return results;
}

/**
 * Utility helper to craft standard JSON HTTP Responses
 */
function createJsonResponse(payload, statusCode) {
  const output = ContentService.createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
    
  return output;
}