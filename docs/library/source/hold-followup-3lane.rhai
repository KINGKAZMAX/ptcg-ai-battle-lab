// Historical project workflow, 2026-08-13. Exported 2026-12-01.
// Absolute path normalized. Requires the original workflow runtime; not a current launcher.
let meta = #{
    name: "hold-followup-3lane",
    description: "Launch Arch/Iono/intel HOLD follow-up lanes without spending CAP",
    phases: [
        #{ title: "Follow-up", detail: "three parallel HOLD lanes" },
    ],
    when_to_use: "UTC 2026-08-13 PTCG HOLD follow-up when Claude fleet cannot start",
};

let lane_schema = #{
    "type": "object",
    "required": ["lane", "summary", "next_step", "submitted"],
    "properties": #{
        "lane": #{ "type": "string" },
        "summary": #{ "type": "string" },
        "next_step": #{ "type": "string" },
        "submitted": #{ "type": "boolean" },
        "report_path": #{ "type": "string" },
    },
};

phase("Follow-up");

let hold = "";
hold += "UTC day 2026-08-13. CAP 4/5 remaining 1 unused. NO_SUBMIT present. ";
hold += "KEEP_ARCH on agent_decks/archaludon_ex_cinderace_top10_recovery_20260813.csv. ";
hold += "no-upload. floors-not-lowered (arch 83 / iono 55 / crustle_min 89 / dual 90). ";
hold += "Do not delete NO_SUBMIT. Do not package. Do not call Kaggle submit. ";
hold += "Do not change agent runtime defaults or reopen ARCH_ALA_RERANK / broad Boss / route force. ";
hold += "Canonical tree: <HISTORICAL_WORKSPACE>/kaggle_pokemon. ";
hold += "Use read_file/grep/run_terminal_command on real files. Do not answer from memory. ";

let arch_prompt = "";
arch_prompt += "ROLE=arch-weakcell. ";
arch_prompt += hold;
arch_prompt += "Mine current Arch weak cells (real_iono, ryotasueyoshi_alakazam_best5, Dragapult route-not-ready). ";
arch_prompt += "Read STATE.md, eval/gate_archaludon.md, and recordings/intel if present. ";
arch_prompt += "Write one research note under report/HOLD_FOLLOWUP_ARCH_WEAKCELL_20260813.md with a single mining/gate next step. ";
arch_prompt += "Do not adopt the failed Night Stretcher own-deck. Do not edit agent/archaludon_agent.py defaults. ";
arch_prompt += "Return JSON {lane, summary, next_step, submitted:false, report_path}.";

let iono_prompt = "";
iono_prompt += "ROLE=iono-realiono. ";
iono_prompt += hold;
iono_prompt += "Follow up real_iono only as diagnostic/mining. ";
iono_prompt += "Read agent/iono_agent.py headers, eval/gate_iono_minimal_baseline.md if present, and current Iono pooled notes. ";
iono_prompt += "Write report/HOLD_FOLLOWUP_IONO_20260813.md with one curriculum-or-mine next step. ";
iono_prompt += "Iono ship floor stays 55 and is currently dark. Do not claim ship. Do not train a new default. ";
iono_prompt += "Return JSON {lane, summary, next_step, submitted:false, report_path}.";

let intel_prompt = "";
intel_prompt += "ROLE=intel-top10. ";
intel_prompt += hold;
intel_prompt += "Read recordings/intel/top10_atlas_live_20260813.json and report/CODEX_TOP10_OWN_DECK_20260813.md. ";
intel_prompt += "Produce one single-lever curriculum/opponent proposal in report/HOLD_FOLLOWUP_INTEL_TOP10_20260813.md. ";
intel_prompt += "Do not clone Top1 Luca / Lucario / Dragapult / Alakazam / Lopunny as a ship list. Do not edit agent brains. ";
intel_prompt += "Return JSON {lane, summary, next_step, submitted:false, report_path}.";

let jobs = [
    #{
        prompt: arch_prompt,
        label: "arch-weakcell",
        capability_mode: "read-write",
        output_schema: lane_schema,
    },
    #{
        prompt: iono_prompt,
        label: "iono-realiono",
        capability_mode: "read-write",
        output_schema: lane_schema,
    },
    #{
        prompt: intel_prompt,
        label: "intel-top10",
        capability_mode: "read-write",
        output_schema: lane_schema,
    },
];

let results = parallel(jobs);
let started = ["arch-weakcell", "iono-realiono", "intel-top10"];
let summaries = [];
let i = 0;
for r in results {
    if r != () && r.success && r.output != () {
        summaries.push(r.output);
    }
    i += 1;
}
log("hold-followup-3lane started " + started.len().to_string() + " lanes; usable=" + summaries.len().to_string());
complete(#{
    lanes: started,
    usable: summaries.len(),
    no_submit: true,
    cap: "4/5",
    recommendation: "KEEP_ARCH",
    summaries: summaries,
});
