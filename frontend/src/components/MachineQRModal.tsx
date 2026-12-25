import { useEffect, useState } from "react";
import QRCode from "qrcode";
import type { MachinePublic } from "../types/system";

interface MachineQRModalProps {
  machine: MachinePublic;
  onClose: () => void;
}

export function MachineQRModal({ machine, onClose }: MachineQRModalProps) {
  const [dataUrl, setDataUrl] = useState<string>("");
  const reportUrl = `${window.location.origin}/?machine=${encodeURIComponent(machine.machine_code)}`;

  useEffect(() => {
    QRCode.toDataURL(reportUrl, { width: 260, margin: 2 })
      .then(setDataUrl)
      .catch(() => setDataUrl(""));
  }, [reportUrl]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
      <div className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 text-center shadow-xl">
        <div className="rounded-xl border-2 border-dashed border-slate-900 p-4">
          <div className="text-xs font-bold uppercase tracking-widest text-slate-500">
            FactoryPilot AI
          </div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{machine.machine_code}</div>
          <div className="text-xs text-slate-600">
            {machine.name} · {machine.location_zone}
          </div>
          {dataUrl ? (
            <img
              src={dataUrl}
              alt={`QR code for ${machine.machine_code}`}
              className="mx-auto my-3 h-52 w-52"
            />
          ) : (
            <div className="mx-auto my-3 flex h-52 w-52 items-center justify-center bg-slate-100 text-xs text-slate-500">
              Generating QR...
            </div>
          )}
          <div className="space-y-0.5 text-xs font-medium text-slate-800">
            <div>Scan to report breakdown by voice</div>
            <div>बोलकर खराबी रिपोर्ट करें</div>
            <div>ಮಾತನಾಡಿ ದೋಷ ವರದಿ ಮಾಡಿ</div>
          </div>
          <div className="mt-2 break-all text-[10px] text-slate-400">{reportUrl}</div>
        </div>

        <div className="flex flex-wrap justify-center gap-2 print:hidden">
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Print Sticker
          </button>
          <a
            href={reportUrl}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Test Scan Link
          </a>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
