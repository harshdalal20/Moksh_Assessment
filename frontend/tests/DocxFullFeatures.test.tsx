import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RevisionComparisonPage } from '../src/pages/RevisionComparisonPage';
import { SupplementaryPage } from '../src/pages/SupplementaryPage';
import * as drawingService from '../src/services/drawingService';
import * as revisionService from '../src/services/revisionService';
import * as supplementaryService from '../src/services/supplementaryService';

describe('Full .docx UI features', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders interactive overlays and persists Title Block override on SupplementaryPage', async () => {
    vi.spyOn(supplementaryService, 'listSupplementaryDrawings').mockResolvedValue([
      {
        id: 'supp-1',
        filename: 'supp_bracket_001.png',
        width: 1200,
        height: 800,
        attribution: 'Supplementary Sample',
        title_block_title: 'Mounting Bracket',
        drawing_number: 'DWG-001',
        bom_count: 1,
        annotation_count: 1,
        created_at: '2026-12-11T00:00:00Z',
      },
    ]);
    vi.spyOn(drawingService, 'listDrawings').mockResolvedValue({
      items: [],
      total: 0,
    });
    vi.spyOn(drawingService, 'getDrawingSheets').mockResolvedValue([]);
    vi.spyOn(supplementaryService, 'getSupplementaryDrawingDetail').mockResolvedValue({
      drawing: {
        id: 'supp-1',
        filename: 'supp_bracket_001.png',
        source_type: 'supplementary',
        source_format: 'png',
        mime_type: 'image/png',
        width: 1200,
        height: 800,
        channels: 3,
        has_ground_truth: false,
        processing_status: 'completed',
        file_path: 'originals/supp_bracket_001.png',
        created_at: '2026-12-11T00:00:00Z',
      },
      attribution: 'Supplementary Sample',
      title_block: {
        id: 'tb-1',
        drawing_number: 'DWG-001',
        title: 'Mounting Bracket',
        revision: 'A',
        author: 'M. Engineer',
        date: '2026-12-01',
        scale: '1:2',
        units: 'mm',
        material: '6061 Aluminum',
        bbox_x: 0.55,
        bbox_y: 0.72,
        bbox_w: 0.42,
        bbox_h: 0.25,
      },
      bom_items: [
        {
          id: 'bom-1',
          item_number: 1,
          part_number: 'MT-BRK-101',
          description: 'Base Plate',
          quantity: 1,
          material: '6061-T6',
          assembly_level: 1,
          bbox_x: 0.5,
          bbox_y: 0.1,
          bbox_w: 0.4,
          bbox_h: 0.1,
        },
      ],
      annotations: [
        {
          id: 'ann-1',
          annotation_type: 'gdt',
          text: 'Position 0.05 mm A B',
          bbox_x: 0.2,
          bbox_y: 0.4,
          bbox_w: 0.2,
          bbox_h: 0.05,
          rotation_deg: 90,
        },
      ],
    });

    const updateTbSpy = vi
      .spyOn(supplementaryService, 'updateTitleBlock')
      .mockResolvedValue({
        id: 'tb-1',
        drawing_number: 'DWG-001',
        title: 'Mounting Bracket',
        revision: 'B',
        author: 'M. Engineer',
        date: '2026-12-01',
        scale: '1:2',
        units: 'mm',
        material: '7075 Aluminum',
        bbox_x: 0.55,
        bbox_y: 0.72,
        bbox_w: 0.42,
        bbox_h: 0.25,
      });

    render(
      <MemoryRouter>
        <SupplementaryPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('6061 Aluminum')).toBeInTheDocument();
    });

    // Interactive overlays rendered on DrawingCanvas for Title Block, BOM, and GD&T
    expect(screen.getByTestId('object-overlay-tb-tb-1')).toBeInTheDocument();
    expect(screen.getByTestId('object-overlay-bom-bom-1')).toBeInTheDocument();
    expect(screen.getByTestId('object-overlay-ann-1')).toBeInTheDocument();
    expect(screen.getByText('90.0°')).toBeInTheDocument();

    // Edit Title Block and verify audit banner
    const editButtons = screen.getAllByRole('button', { name: 'Edit' });
    fireEvent.click(editButtons[0]);

    fireEvent.click(screen.getByRole('button', { name: 'Save Override' }));
    await waitFor(() => {
      expect(
        screen.getByText(/Title Block override saved and recorded in Audit History/i)
      ).toBeInTheDocument();
    });
    expect(updateTbSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByText('7075 Aluminum')).toBeInTheDocument();
  });

  it('displays Metadata, Title Block & BOM Changes on RevisionComparisonPage', async () => {
    vi.spyOn(revisionService, 'listRevisionPairs').mockResolvedValue([
      {
        pair_key: 'eng_pair_1',
        is_synthetic: true,
        manifest_path: null,
        notes: null,
        revision_a: {
          id: 'rev-a',
          pair_key: 'eng_pair_1',
          revision_label: 'A',
          drawing_id: 'draw-a',
          is_synthetic: true,
          manifest_path: null,
          notes: null,
          created_at: '2026-12-11T00:00:00Z',
        },
        revision_b: {
          id: 'rev-b',
          pair_key: 'eng_pair_1',
          revision_label: 'B',
          drawing_id: 'draw-b',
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
      id: 'draw-a',
      filename: 'rev_a.png',
      source_type: 'supplementary',
      mime_type: 'image/png',
      width: 800,
      height: 600,
      channels: 3,
      has_ground_truth: false,
      processing_status: 'completed',
      file_path: 'originals/rev_a.png',
      created_at: '2026-12-11T00:00:00Z',
    });
    vi.spyOn(drawingService, 'listDrawingObjects').mockResolvedValue({
      drawing_id: 'draw-a',
      has_ground_truth: false,
      items: [],
    });
    vi.spyOn(revisionService, 'compareRevisions').mockResolvedValue({
      comparison_id: 'comp-meta-1',
      pair_key: 'eng_pair_1',
      revision_a_id: 'rev-a',
      revision_b_id: 'rev-b',
      is_synthetic: true,
      was_aligned: false,
      summary: {
        added: 0,
        removed: 0,
        moved: 0,
        modified_region: 0,
        total_changes: 0,
      },
      metadata_diffs: {
        title_block_diffs: [
          {
            field: 'material',
            change_type: 'modified',
            old_value: '6061 Aluminum',
            new_value: '7075 Aluminum',
          },
        ],
        bom_diffs: [
          {
            change_type: 'modified',
            part_number: 'FST-M8',
            item_number: 1,
            description: 'Bolt',
            old_quantity: 4,
            new_quantity: 6,
            old_material: 'Steel',
            new_material: 'SS316',
            changes: ['quantity: 4 -> 6'],
          },
        ],
        annotation_diffs: [],
        total_metadata_changes: 2,
      },
      overlay_url: '/api/v1/revisions/comparisons/comp-meta-1/overlay',
      diffs: [],
      created_at: '2026-12-11T00:00:00Z',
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
      expect(screen.getByLabelText('Metadata and BOM diffs')).toBeInTheDocument();
    });
    expect(screen.getByText('7075 Aluminum')).toBeInTheDocument();
    expect(screen.getByText('quantity: 4 -> 6')).toBeInTheDocument();
  });
});
