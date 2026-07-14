import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';

export interface ReportsPdfRunRow {
  id: string;
  kind: string;
  assumptionVersion: string;
  funding: string;
  surplus: string;
  netDuration: string;
  createdBy: string;
  createdAt: string;
  detail?: {
    metrics: { label: string; value: string }[];
    sensitivity: { label: string; surplus: string; changePct: string }[];
    scenarios: { label: string; change: string }[];
    balanceSensitivity: { label: string; assets: string; liabilities: string }[];
  };
}

export interface ReportsPdfInput {
  generatedAt: string;
  summary: {
    totalRuns: string;
    kindCount: string;
    latestRun: string;
    latestKind: string;
  };
  kindDistribution: { label: string; count: string }[];
  surplusHistory: { index: string; surplus: string; funding: string }[];
  runs: ReportsPdfRunRow[];
}

const MARGIN = 14;
const FOOTER =
  'Documento gerado pela plataforma ALM. Registro para auditoria; nao constitui recomendacao de investimento.';
const LOGO_URL = 'logo-alm-light.png';
const LOGO_WIDTH_MM = 42;
const LOGO_HEIGHT_MM = 18.7;

function loadImageDataUrl(src: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        reject(new Error('Canvas unavailable'));
        return;
      }
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0);
      resolve(canvas.toDataURL('image/png'));
    };
    img.onerror = () => reject(new Error(`Failed to load ${src}`));
    img.src = src;
  });
}

function addSectionTitle(doc: jsPDF, title: string, y: number): number {
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.setTextColor(27, 42, 58);
  doc.text(title, MARGIN, y);
  doc.setFont('helvetica', 'normal');
  return y + 8;
}

function table(doc: jsPDF, head: string[][], body: string[][], startY: number): number {
  autoTable(doc, {
    head,
    body,
    startY,
    margin: { left: MARGIN, right: MARGIN },
    styles: { fontSize: 8, cellPadding: 2.5 },
    headStyles: { fillColor: [46, 111, 176], textColor: 255 },
    alternateRowStyles: { fillColor: [246, 249, 252] },
  });
  return (doc as jsPDF & { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 10;
}

/** Build and download a PDF snapshot of the reports page data. */
export async function exportReportsPdf(
  input: ReportsPdfInput,
  filename = 'relatorios_auditoria_alm.pdf',
): Promise<void> {
  const doc = new jsPDF({ unit: 'mm', format: 'a4' });
  let y = MARGIN;

  try {
    const logo = await loadImageDataUrl(LOGO_URL);
    doc.addImage(logo, 'PNG', MARGIN, y - 2, LOGO_WIDTH_MM, LOGO_HEIGHT_MM);
    y += LOGO_HEIGHT_MM + 4;
  } catch {
    // Logo is optional; continue without it if the asset fails to load.
  }

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(16);
  doc.setTextColor(27, 42, 58);
  doc.text('Relatorios e trilha de auditoria', MARGIN, y);
  y += 8;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(82, 98, 119);
  doc.text(`Gerado em: ${input.generatedAt}`, MARGIN, y);
  y += 10;

  y = addSectionTitle(doc, 'Resumo', y);
  y = table(
    doc,
    [['Indicador', 'Valor']],
    [
      ['Execucoes registradas', input.summary.totalRuns],
      ['Tipos de calculo', input.summary.kindCount],
      ['Ultima execucao', input.summary.latestRun],
      ['Tipo da ultima execucao', input.summary.latestKind],
    ],
    y,
  );

  if (input.kindDistribution.length) {
    y = addSectionTitle(doc, 'Distribuicao por tipo', y);
    y = table(
      doc,
      [['Tipo', 'Quantidade']],
      input.kindDistribution.map((row) => [row.label, row.count]),
      y,
    );
  }

  if (input.surplusHistory.length) {
    y = addSectionTitle(doc, 'Historico do dashboard (ultimas execucoes)', y);
    y = table(
      doc,
      [['#', 'Saldo patrimonial', 'Indice de cobertura (%)']],
      input.surplusHistory.map((row) => [row.index, row.surplus, row.funding]),
      y,
    );
  }

  if (y > 240) {
    doc.addPage();
    y = MARGIN;
  }

  y = addSectionTitle(doc, 'Trilha de auditoria', y);
  y = table(
    doc,
    [['#', 'Tipo', 'Premissas', 'Cobertura', 'Saldo', 'Dur. liquida', 'Gerado por', 'Data/hora']],
    input.runs.map((r) => [
      r.id,
      r.kind,
      r.assumptionVersion,
      r.funding,
      r.surplus,
      r.netDuration,
      r.createdBy,
      r.createdAt,
    ]),
    y,
  );

  for (const run of input.runs) {
    if (!run.detail) continue;

    if (y > 230) {
      doc.addPage();
      y = MARGIN;
    }

    y = addSectionTitle(doc, `Detalhe da execucao #${run.id} (${run.kind})`, y);

    y = table(
      doc,
      [['Metrica', 'Valor']],
      run.detail.metrics.map((m) => [m.label, m.value]),
      y,
    );

    if (run.detail.sensitivity.length) {
      if (y > 230) {
        doc.addPage();
        y = MARGIN;
      }
      y = addSectionTitle(doc, 'Sensibilidade do saldo patrimonial', y);
      y = table(
        doc,
        [['Cenario', 'Saldo', 'Variacao (%)']],
        run.detail.sensitivity.map((s) => [s.label, s.surplus, s.changePct]),
        y,
      );
    }

    if (run.detail.scenarios.length) {
      if (y > 230) {
        doc.addPage();
        y = MARGIN;
      }
      y = addSectionTitle(doc, 'Cenarios adversos', y);
      y = table(
        doc,
        [['Cenario', 'Variacao do saldo']],
        run.detail.scenarios.map((s) => [s.label, s.change]),
        y,
      );
    }

    if (run.detail.balanceSensitivity.length) {
      if (y > 230) {
        doc.addPage();
        y = MARGIN;
      }
      y = addSectionTitle(doc, 'Ativos x passivos sob choques da curva', y);
      y = table(
        doc,
        [['Cenario', 'PV ativos', 'PV passivos']],
        run.detail.balanceSensitivity.map((s) => [s.label, s.assets, s.liabilities]),
        y,
      );
    }
  }

  const pageCount = doc.getNumberOfPages();
  for (let i = 1; i <= pageCount; i++) {
    doc.setPage(i);
    doc.setFontSize(7);
    doc.setTextColor(132, 147, 165);
    doc.text(FOOTER, MARGIN, 290);
    doc.text(`Pagina ${i} de ${pageCount}`, 190, 290, { align: 'right' });
  }

  doc.save(filename);
}
