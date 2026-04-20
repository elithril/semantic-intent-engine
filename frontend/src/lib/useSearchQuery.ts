import { useMutation } from '@tanstack/react-query';

import { searchRag } from './api';
import type { SearchRequest, SearchResponse } from './types';

export function useSearchMutation() {
  return useMutation<SearchResponse, Error, SearchRequest>({
    mutationKey: ['rag-search'],
    mutationFn: searchRag,
  });
}
