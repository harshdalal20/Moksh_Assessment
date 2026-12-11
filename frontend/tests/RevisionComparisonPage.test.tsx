import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RevisionComparisonPage } from '../src/pages/RevisionComparisonPage';
import * as drawingService from '../src/services/drawingService';
import * as revisionService from '../src/services/revisionService';

describe('RevisionComparisonPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('shows empty state when no synthetic pairs exist', async () => {
    vi.spyOn(revisionService, 'listRevisionPairs').mockResolvedValue([]);

    render(
      <MemoryRouter>
        <RevisionComparisonPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText('No synthetic revision pairs registered')
      ).toBeInTheDocument();
    });
  });

  it('runs synthetic comparison, displays summary cards, and toggles difference overlay', async () => {
    vi.spyOn(revisionService, 'listRevisionPairs').mockResolvedValue([
      {
        pair_key: 'synthetic_pair_001',
        is_synthetic: true,
        manifest_path: 'sample_data/change_manifests/pair_001.json',
        notes: 'Synthetic test pair',
        revision_a: {
          id: 'rev-a-1',
          pair_key: 'synthetic_pair_001',
          revision_label: 'A',
          drawing_id: 'draw-a-1',
          is_synthetic: true,
          manifest_path: 'sample_data/change_manifests/pair_001.json',
          notes: null,
          created_at: '2026-12-10T00:00:00Z',
        },
        revision_b: {
          id: 'rev-b-1',
          pair_key: 'synthetic_pair_001',
          revision_label: 'B',
          drawing_id: 'draw-b-1',
          is_synthetic: true,
          manifest_path: 'sample_data/change_manifests/pair_001.json',
          notes: null,
          created_at: '2026-12-10T00:00:00Z',
        },
      },
    ]);

    vi.spyOn(drawingService, 'getDrawingDetail').mockResolvedValue({
      id: 'draw-a-1',
      filename: 'rev_a_001.png',
      source_type: 'floorplancad',
      mime_type: 'image/png',
      width: 1000,
      height: 800,
      channels: 3,
      has_ground_truth: true,
      processing_status: 'completed',
      file_path: 'originals/rev_a_001.png',
      created_at: '2026-12-10T00:00:00Z',
    });

    vi.spyOn(drawingService, 'listDrawingObjects').mockResolvedValue({
      drawing_id: 'draw-a-1',
      has_ground_truth: true,
      items: [],
    });

    vi.spyOn(revisionService, 'compareRevisions').mockResolvedValue({
      comparison_id: 'comp-1',
      pair_key: 'synthetic_pair_001',
      revision_a_id: 'rev-a-1',
      revision_b_id: 'rev-b-1',
      is_synthetic: true,
      was_aligned: false,
      summary: {
        added: 2,
        removed: 1,
        moved: 2,
        modified_region: 0,
        total_changes: 5,
      },
      overlay_url: '/api/v1/revisions/comparisons/comp-1/overlay',
      diffs: [
        {
          id: 'diff-1',
          change_type: 'added',
          object_class: 'sink',
          source_object_a_id: null,
          source_object_b_id: 'obj-b-sink',
          bbox_x: 0.72,
          bbox_y: 0.2,
          bbox_w: 0.08,
          bbox_h: 0.08,
          iou_score: null,
          displacement_px: null,
          overlay_path: 'overlays/comp-1.png',
          created_at: '2026-12-10T00:00:00Z',
        },
        {
          id: 'diff-2',
          change_type: 'removed',
          object_class: 'tv_cabinet',
          source_object_a_id: 'obj-a-tv',
          source_object_b_id: null,
          bbox_x: 0.15,
          bbox_y: 0.12,
          bbox_w: 0.18,
          bbox_h: 0.05,
          iou_score: null,
          displacement_px: null,
          overlay_path: 'overlays/comp-1.png',
          created_at: '2026-12-10T00:00:00Z',
        },
      ],
      created_at: '2026-12-10T00:00:00Z',
    });

    render(
      <MemoryRouter>
        <RevisionComparisonPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Synthetic Rev A')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Compare Revisions' }));

    await waitFor(() => {
      expect(screen.getByLabelText('Comparison summary')).toBeInTheDocument();
    });

    expect(screen.getByText('sink')).toBeInTheDocument();
    expect(screen.getByText('tv_cabinet')).toBeInTheDocument();

    // Overlay image is rendered by default after comparison
    expect(screen.getByAltText('Revision difference overlay')).toBeInTheDocument();

    // Toggle off difference overlay
    const toggle = screen.getByRole('checkbox', { name: 'Difference Overlay' });
    fireEvent.click(toggle);
    expect(
      screen.queryByAltText('Revision difference overlay')
    ).not.toBeInTheDocument();
  });
});
