'use client';
import { useEffect } from 'react';
import { migrateProfiles } from './fee-profiles';

export function FeeMigration() {
  useEffect(() => {
    void migrateProfiles();
  }, []);
  return null;
}
