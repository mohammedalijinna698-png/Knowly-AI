import { Children, isValidElement, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, Copy } from 'lucide-react';

function CodeBlock({ language, code }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="md-code-block">
      <div className="md-code-header">
        <span>{language || 'code'}</span>
        <button type="button" className="md-code-copy-btn" onClick={handleCopy}>
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

function safeUrlTransform(url, key) {
  const value = String(url || '').trim();
  if (!/^[a-z][a-z\d+.-]*:/i.test(value)) return value;
  if (/^https?:/i.test(value)) return value;
  if (key === 'href' && /^mailto:/i.test(value)) return value;
  return '';
}

const markdownComponents = {
  h1: ({ children }) => <h1 className="md-heading md-h1">{children}</h1>,
  h2: ({ children }) => <h2 className="md-heading md-h2">{children}</h2>,
  h3: ({ children }) => <h3 className="md-heading md-h3">{children}</h3>,
  h4: ({ children }) => <h4 className="md-heading md-h4">{children}</h4>,
  h5: ({ children }) => <h5 className="md-heading md-h5">{children}</h5>,
  h6: ({ children }) => <h6 className="md-heading md-h6">{children}</h6>,
  p: ({ children }) => <p className="md-paragraph">{children}</p>,
  ul: ({ children, className }) => (
    <ul className={`md-list md-unordered-list ${className || ''}`}>{children}</ul>
  ),
  ol: ({ children, className, start }) => (
    <ol className={`md-list md-ordered-list ${className || ''}`} start={start}>
      {children}
    </ol>
  ),
  blockquote: ({ children }) => (
    <blockquote className="md-blockquote">{children}</blockquote>
  ),
  hr: () => <hr className="md-hr" />,
  a: ({ href, children, ...props }) => {
    const external = /^https?:/i.test(href || '');
    return (
      <a
        {...props}
        href={href}
        target={external ? '_blank' : undefined}
        rel={external ? 'noopener noreferrer' : undefined}
        className="md-link"
      >
        {children}
      </a>
    );
  },
  img: ({ src, alt }) => (
    <img
      src={src}
      alt={alt || ''}
      loading="lazy"
      referrerPolicy="no-referrer"
      className="md-image"
    />
  ),
  code: ({ className, children, ...props }) => (
    <code
      {...props}
      className={className || 'md-inline-code'}
    >
      {children}
    </code>
  ),
  pre: ({ children }) => {
    const codeElement = Children.toArray(children).find(isValidElement);
    if (!codeElement) return <pre>{children}</pre>;

    const languageClass = codeElement.props.className || '';
    const language = /language-([\w-]+)/.exec(languageClass)?.[1] || '';
    const code = String(codeElement.props.children ?? '').replace(/\n$/, '');
    return <CodeBlock language={language} code={code} />;
  },
  table: ({ children }) => (
    <div className="md-table-wrap">
      <table className="md-table">{children}</table>
    </div>
  ),
  input: ({ type, checked }) => (
    <input type={type} checked={checked} disabled readOnly className="md-task-checkbox" />
  ),
};

export default function MarkdownRenderer({ content, isStreaming = false }) {
  return (
    <div className="md-body">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={markdownComponents}
        urlTransform={safeUrlTransform}
      >
        {String(content || '')}
      </ReactMarkdown>
      {isStreaming && <span className="md-stream-cursor" aria-hidden="true" />}
    </div>
  );
}
