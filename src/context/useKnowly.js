import { createContext, useContext } from 'react';

export const KnowlyContext = createContext(null);

export function useKnowly() {
  const ctx = useContext(KnowlyContext);
  if (!ctx) {
    throw new Error('useKnowly must be used inside KnowlyProvider');
  }
  return ctx;
}
