import React from 'react';
import { gatewayErrorInfo } from './ai-client.js';

export default function AIError({ error, t }) {
  if (!error) return null;
  const { code, providerStatus } = gatewayErrorInfo(error);
  return <p role="alert">{t.aiErrors[code] ?? t.aiErrors.default}
    <small className="ai-error-code">{code}{providerStatus ? ` · HTTP ${providerStatus}` : ''}</small>
  </p>;
}
