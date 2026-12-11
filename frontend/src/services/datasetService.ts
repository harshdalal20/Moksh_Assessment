import { apiClient } from './api';
import {
  DatasetIngestRequest,
  DatasetIngestResponse,
  SampleAnnotationsResponse,
  SampleDetail,
  SampleListResponse,
} from '../types/drawing';

export interface ListDatasetSamplesParams {
  skip?: number;
  limit?: number;
  class_name?: string;
}

export async function ingestDataset(
  payload: DatasetIngestRequest
): Promise<DatasetIngestResponse> {
  const response = await apiClient.post<DatasetIngestResponse>(
    '/dataset/ingest',
    payload,
    { timeout: 300000 }
  );
  return response.data;
}

export async function listDatasetSamples(
  params?: ListDatasetSamplesParams
): Promise<SampleListResponse> {
  const query: Record<string, string | number> = {};
  if (params?.skip !== undefined) {
    query.skip = params.skip;
  }
  if (params?.limit !== undefined) {
    query.limit = params.limit;
  }
  if (params?.class_name) {
    query.class_name = params.class_name;
  }

  const response = await apiClient.get<SampleListResponse>('/dataset/samples', {
    params: query,
  });
  return response.data;
}

export async function getDatasetSample(
  sampleId: string
): Promise<SampleDetail> {
  const response = await apiClient.get<SampleDetail>(
    `/dataset/samples/${encodeURIComponent(sampleId)}`
  );
  return response.data;
}

export async function getSampleAnnotations(
  sampleId: string,
  classNames?: string[]
): Promise<SampleAnnotationsResponse> {
  const searchParams = new URLSearchParams();
  if (classNames && classNames.length > 0) {
    for (const cls of classNames) {
      searchParams.append('class_name', cls);
    }
  }

  const response = await apiClient.get<SampleAnnotationsResponse>(
    `/dataset/samples/${encodeURIComponent(sampleId)}/annotations`,
    { params: searchParams }
  );
  return response.data;
}
