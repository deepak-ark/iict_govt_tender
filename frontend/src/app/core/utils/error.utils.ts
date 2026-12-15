/**
 * Safely extracts a user-friendly error message string from backend API error responses.
 * Handles FastAPI / Pydantic validation errors (where detail is an array of error objects),
 * standard detail strings, nested detail objects, and network/HTTP errors.
 */
export function extractErrorMessage(err: unknown, fallback = 'Unable to process your request. Please try again.'): string {
  if (!err) {
    return fallback;
  }

  const errorObj = err as any;

  // Network connection error
  if (errorObj.status === 0) {
    return 'Unable to reach the server. Please check your network connection.';
  }

  const payload = errorObj.error ?? errorObj;

  // 1. FastAPI / Pydantic 422 validation errors: detail is an array of objects
  if (Array.isArray(payload?.detail)) {
    const messages = payload.detail
      .map((item: any) => {
        if (!item) return '';
        if (typeof item === 'string') return item;

        // Context reason (e.g. from email-validator: "An email address cannot end with a period.")
        const reason = typeof item.ctx?.reason === 'string' ? item.ctx.reason : '';
        let msg = typeof item.msg === 'string' ? item.msg : (typeof item.message === 'string' ? item.message : '');

        if (reason) {
          return capitalize(reason);
        }

        if (msg) {
          // Clean up common prefixes like "value is not a valid email address: " or "Value error, "
          msg = msg.replace(/^value is not a valid email address:\s*/i, '');
          msg = msg.replace(/^value error,\s*/i, '');
          return capitalize(msg);
        }

        return '';
      })
      .filter((m: string) => !!m);

    if (messages.length > 0) {
      return messages.join('. ');
    }
  }

  // 2. detail is a string
  if (typeof payload?.detail === 'string') {
    return payload.detail;
  }

  // 3. detail is an object with message or msg
  if (payload?.detail && typeof payload.detail === 'object') {
    if (typeof payload.detail.message === 'string') return payload.detail.message;
    if (typeof payload.detail.msg === 'string') return payload.detail.msg;
  }

  // 4. payload has a message property
  if (typeof payload?.message === 'string') {
    return payload.message;
  }

  // 5. payload itself is a string
  if (typeof payload === 'string' && payload.trim()) {
    return payload;
  }

  // 6. err.message if not a generic Angular HTTP failure string
  if (typeof errorObj?.message === 'string' && !errorObj.message.includes('Http failure response')) {
    return errorObj.message;
  }

  return fallback;
}

function capitalize(text: string): string {
  if (!text) return '';
  return text.charAt(0).toUpperCase() + text.slice(1);
}
