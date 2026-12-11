import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DrawingViewerPage } from '../src/pages/DrawingViewerPage';
import { RevisionComparisonPage } from '../src/pages/RevisionComparisonPage';
import { AppLayout } from '../src/components/AppLayout';
import * as aiService from '../src/services/aiService';
import * as apiService from '../src/services/api';
import * as drawingService from '../src/services/drawingService';
import * as revisionService from '../src/services/revisionService';

describe('LLM UI integrations', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('shows LLM availability in the header without exposing provider details', async () => {
    vi.spyOn(apiService, 'checkHealth').mockResolvedValue({ status: 'ok', database: 'connected' });
    vi.spyOn(aiService, 'getAiStatus').mockResolvedValue({
      provider: 'sandbase', configured: true, model: 'deepseek/deepseek-v4.1-flash:free',
    });
    render(<MemoryRouter><AppLayout /></MemoryRouter>);
    expect(await screen.findByText('LLM:')).toBeInTheDocument();
    expect(screen.getByText('Ready')).toBeInTheDocument();
    expect(screen.queryByText(/sandbase|deepseek|gemini/i)).not.toBeInTheDocument();
  });

  it('triggers LLM object analysis without displaying the provider model', async () => {
    vi.spyOn(drawingService, 'listDrawingObjects')
      .mockResolvedValueOnce({
        drawing_id: 'upload-1',
        has_ground_truth: false,
        items: [],
      })
      .mockResolvedValueOnce({
        drawing_id: 'upload-1',
        has_ground_truth: false,
        items: [
          {
            id: 'pred-1',
            drawing_id: 'upload-1',
            class_id: 1,
            original_label: 'single_door',
            current_label: 'single_door',
            category_group: 'doors',
            is_stuff: false,
            display_color: '#E11D48',
            annotation_source: 'prediction',
            source_sample_id: null,
            bbox_x: 0.2,
            bbox_y: 0.3,
            bbox_w: 0.1,
            bbox_h: 0.1,
            pixel_bbox: { x: 200, y: 300, width: 100, height: 100 },
            mask_data: null,
            confidence: 0.91,
            is_corrected: false,
            created_at: '2026-12-11T00:00:00Z',
          },
        ],
      });

    vi.spyOn(drawingService, 'getDrawingObjectCounts').mockResolvedValue({
      drawing_id: 'upload-1',
      total: 1,
      by_class: [],
      by_category_group: [],
    });
    vi.spyOn(drawingService, 'listAnnotationClasses').mockResolvedValue([]);
    vi.spyOn(drawingService, 'getDrawingDetail').mockResolvedValue({
      id: 'upload-1',
      filename: 'uploaded_plan.png',
      source_type: 'user_upload',
      mime_type: 'image/png',
      width: 1000,
      height: 1000,
      channels: 3,
      has_ground_truth: false,
      processing_status: 'completed',
      file_path: 'originals/uploaded_plan.png',
      created_at: '2026-12-11T00:00:00Z',
    });

    const analyzeSpy = vi
      .spyOn(aiService, 'analyzeDrawingObjects')
      .mockResolvedValue({
        drawing_id: 'upload-1',
        model: 'deepseek/deepseek-v4.1-flash:free',
        predicted_count: 1,
        job_id: 'job-ai-1',
        items: [],
      });

    render(
      <MemoryRouter initialEntries={['/drawings/upload-1']}>
        <Routes>
          <Route path="/drawings/:drawingId" element={<DrawingViewerPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: 'Analyze Objects (LLM)' })
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole('button', { name: 'Analyze Objects (LLM)' })
    );

    await waitFor(() => {
      expect(
        screen.getByText(/LLM detected 1 predicted object/i)
      ).toBeInTheDocument();
    });
    expect(analyzeSpy).toHaveBeenCalledWith('upload-1');
    expect(screen.queryByText(/sandbase|deepseek|gemini/i)).not.toBeInTheDocument();
    expect(screen.getByTestId('object-overlay-pred-1')).toBeInTheDocument();
  });

  it('summarizes revision diffs with LLM without displaying the provider model', async () => {
    vi.spyOn(revisionService, 'listRevisionPairs').mockResolvedValue([
      {
        pair_key: 'synthetic_pair_001',
        is_synthetic: true,
        manifest_path: null,
        notes: null,
        revision_a: {
          id: 'rev-a-1',
          pair_key: 'synthetic_pair_001',
          revision_label: 'A',
          drawing_id: 'draw-a-1',
          is_synthetic: true,
          manifest_path: null,
          notes: null,
          created_at: '2026-12-11T00:00:00Z',
        },
        revision_b: {
          id: 'rev-b-1',
          pair_key: 'synthetic_pair_001',
          revision_label: 'B',
          drawing_id: 'draw-b-1',
          is_synthetic: true,
          manifest_path: null,
          notes: null,
          created_at: '2026-12-11T00:00:00Z',
        },
      },
    ]);
    vi.spyOn(drawingService, 'listDrawings').mockResolvedValue({
      items: [],
      total: 0,
    });
    vi.spyOn(drawingService, 'getDrawingDetail').mockResolvedValue({
      id: 'draw-a-1',
      filename: 'rev_a.png',
      source_type: 'floorplancad',
      mime_type: 'image/png',
      width: 1000,
      height: 800,
      channels: 3,
      has_ground_truth: true,
      processing_status: 'completed',
      file_path: 'originals/rev_a.png',
      created_at: '2026-12-11T00:00:00Z',
    });
    vi.spyOn(drawingService, 'listDrawingObjects').mockResolvedValue({
      drawing_id: 'draw-a-1',
      has_ground_truth: true,
      items: [],
    });
    vi.spyOn(revisionService, 'compareRevisions').mockResolvedValue({
      comparison_id: 'comp-ai-1',
      pair_key: 'synthetic_pair_001',
      revision_a_id: 'rev-a-1',
      revision_b_id: 'rev-b-1',
      is_synthetic: true,
      was_aligned: false,
      summary: {
        added: 1,
        removed: 0,
        moved: 0,
        modified_region: 0,
        total_changes: 1,
      },
      overlay_url: '/api/v1/revisions/comparisons/comp-ai-1/overlay',
      diffs: [
        {
          id: 'diff-1',
          change_type: 'added',
          object_class: 'sink',
          source_object_a_id: null,
          source_object_b_id: 'obj-sink-1',
          bbox_x: 0.7,
          bbox_y: 0.2,
          bbox_w: 0.1,
          bbox_h: 0.1,
          iou_score: null,
          displacement_px: null,
          overlay_path: null,
          created_at: '2026-12-11T00:00:00Z',
        },
      ],
      created_at: '2026-12-11T00:00:00Z',
    });

    const summarizeSpy = vi
      .spyOn(aiService, 'summarizeComparison')
      .mockResolvedValue({
        comparison_id: 'comp-ai-1',
        pair_key: 'synthetic_pair_001',
        model: 'deepseek/deepseek-v4.1-flash:free',
        summary: 'Added one sink fixture in the utility room.',
        highlights: ['Added sink at upper right'],
        engineering_impact: 'Update plumbing connection schedule.',
      });

    render(
      <MemoryRouter>
        <RevisionComparisonPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: 'Compare Revisions' })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Compare Revisions' }));

    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: 'Explain Changes (LLM)' })
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole('button', { name: 'Explain Changes (LLM)' })
    );

    await waitFor(() => {
      expect(
        screen.getByText('Added one sink fixture in the utility room.')
      ).toBeInTheDocument();
    });
    expect(summarizeSpy).toHaveBeenCalledWith('comp-ai-1');
    expect(screen.queryByText(/sandbase|deepseek|gemini/i)).not.toBeInTheDocument();
    expect(screen.getByText('Added sink at upper right')).toBeInTheDocument();
  });
});
