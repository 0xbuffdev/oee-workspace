# SEF1 resource research for curriculum 2026.11.1

This is **not an active resource map**. For curriculum 2026.12.1, see the [proposed reading plan](SEF1-2026.12.1-REVIEW.md).

The module review began on 2026-11-20 at OEE commit `67416343f3eab17ada5d3c79ae6cc782524c29ff`. The [41-lesson study](SEF1-LESSON-MAP.md) and [export check on 2026-12-02](SEF1-LESSON-MAP.md#signed-release-export-checkpoint-2026-12-02) record the course identifiers and evidence available at the time.

Nand to Tetris teaches the 16-bit Hack computer. SEF1 uses its own eight-bit architecture. The [activation review](SEF1-ACTIVATION-REVIEW.md) explains where the two differ and which examples were useful.

| Module | Coverage on reviewed source | Optional references | Known gap requiring review |
| --- | --- | --- | --- |
| 1. Bits and Representation | partial | R91 (section-titles: Numbers, Text) | Confirmed sections introduce binary values and character encodings but do not independently cover OEE's address-versus-value distinction, historical switching devices or physical voltage/noise assumptions. Follow the canonical course for those topics. |
| 2. Logic Gates | mapped | R89 (projects: 1); B7 (chapters: 1) | No documented gap on that source |
| 3. Registers and Memory | partial | R89 (projects: 3); B7 (chapters: 3) | Official project uses Hack's 16-bit registers and large RAM hierarchy, not OEE's four-cell eight-bit store. Its sequential-logic work does not independently teach OEE's bus contention, clock-edge and reset convention checks. Adapt explicitly. |
| 4. Arithmetic and ALU | partial | R89 (projects: 2); B7 (chapters: 2) | Official materials implement the 16-bit Hack adders/ALU, not OEE's eight-bit carry chain, modulo-256 behavior and selected-result zero detector. These OEE-specific checks remain to be practiced independently. |
| 5. Processor Execution | partial | R89 (projects: 5); B7 (chapters: 5) | Project 5 uses a different Hack datapath and instruction encoding. It does not establish the OEE two-byte fetch, atomic state commit or fault-state semantics. Use the canonical OEE machine for those investigations. |
| 6. Instructions and Programs | partial | R89 (projects: 4); B7 (chapters: 4) | Project 4 uses Hack assembly and machine language, not OEE's two-byte aligned opcodes, ADDI/ANDI, conditional JZ or illegal-address behavior. Do not reuse Hack branch traces as OEE answers. |
| 7. Devices and Boot | partial | R89 (projects: 5); B7 (chapters: 5) | Computer Architecture project demonstrates memory-mapped screen/keyboard but does not explain OEE's firmware, bootloader, persistent storage/file-system boundary or polling-versus-interrupt distinctions. Those require additional independent sources. |
| 8. Computer System Integration | partial | R89 (projects: 5); B7 (chapters: 5) | Project 5 integrates Hack's 16-bit components, not the OEE eight-bit program-to-output trace or its required fault injection, assumptions and limitations defense. OEE's final integration evidence must use the canonical model. |
