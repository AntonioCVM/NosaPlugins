# -*- coding: utf-8 -*-
"""
NOSA.RebarAutomate — Detailing & Tools tab: batches, partitions, detailing, views, schedules, exports.
Methods of RebarAutomateWindow (T8.5 split of ui.py): ui.py loads the shared modules once and
hands them over with bind(), so these methods keep using the same names as before.
"""
try:
    unicode
except NameError:
    unicode = str  # CPython 3 compat


def bind(namespace):
    """Share ui.py's module-level names (modules, helpers, constants) with this module."""
    own = _OWN
    for key, value in namespace.items():
        if not key.startswith('__') and key not in own:
            globals()[key] = value


class ToolsMixin(object):
    # ── Detailing & Tools — dashboard (Phase 1 placeholders) ────────────────
    # Every handler below is wired (not disabled) so the button gives real
    # feedback when clicked, but does nothing yet — each one's actual logic
    # is a Phase 5 (Modify/Detailing Tools) or later deliverable. Kept as
    # one line per handler here deliberately: there is no shared behaviour
    # to factor out yet, and pre-building an abstraction for behaviour that
    # doesn't exist yet would be exactly the speculative generality this
    # project avoids elsewhere.

    # ── Batch Manager (Phase F1) ─────────────────────────────────────────

    def _refresh_batch_list(self):
        """Repopulates LstBatches from rebar_batch.RebarBatch.list_batches
        — one formatted row per distinct batch_id, storing the RAW
        batch_id string as each ListBoxItem's own Tag so Select/Delete
        don't need to re-parse the displayed text."""
        self.LstBatches.Items.Clear()
        try:
            batches = rebar_batch.RebarBatch.list_batches(self.doc)
        except Exception as e:
            forms.alert(u'Could not list batches:\n{}'.format(e))
            return
        if not batches:
            item = SWC.ListBoxItem()
            item.Content = u'(no NOSA RebarAutomate batches found in this document)'
            item.IsEnabled = False
            self.LstBatches.Items.Add(item)
            return
        for b in batches:
            item = SWC.ListBoxItem()
            item.Content = u'{}   —   {} bar(s)   —   {}'.format(
                b['batch_id'], b['count'], b.get('standard_code') or u'?')
            item.Tag = b['batch_id']
            self.LstBatches.Items.Add(item)

    def _selected_batch_id(self):
        selected = self.LstBatches.SelectedItem
        if selected is None:
            return None
        return getattr(selected, 'Tag', None)

    def _same_document(self, uiapp):
        """The window stays bound to the model it was opened on; refuse to act on another."""
        uidoc = uiapp.ActiveUIDocument
        try:
            if self.doc.IsValidObject and uidoc is not None and uidoc.Document.Equals(self.doc):
                return True
            title = self.doc.Title if self.doc.IsValidObject else u'a closed model'
        except Exception:
            title = u'a closed model'
        forms.alert(u'RebarAutomate is open for "{}". Switch back to that model, or close '
                    u'and reopen RebarAutomate for the current one.'.format(title),
                    title=u'RebarAutomate')
        return False

    def _in_revit(self, action):
        """Queue a model change for Revit's next API call (the window is modeless)."""
        self._model_action_handler.pending = action
        self._model_action_event.Raise()

    def RenumberPartition_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._renumber_partition)

    def _renumber_partition(self):
        partition = self._partition()
        confirmed = forms.alert(
            u'Renumber every non-finalized NOSA bar of partition "{}" with BS 8666 marks '
            u'(01, 02 ...)? Bar tags and schedules will show the new marks.'.format(
                partition or u'(none)'),
            title=u'RebarAutomate — Renumber Partition', yes=True, no=True)
        if not confirmed:
            return
        ctx = {'standard': self.ra_standard, 'mark_prefix': partition}
        with nosa_tx.revit_transaction(u'NOSA — Renumber Partition'):
            summary = rebar_marking.renumber_partition(self.doc, ctx)
        locked = summary.get('locked_by_others', 0)
        forms.alert(u'{} bar mark(s) given to {} Rebar element(s); {} varying set(s).{}'.format(
            summary.get('total_positions', 0), summary.get('total_bars', 0), summary.get('varying_sets', 0),
            u'\n{} bar(s) are being edited by another user: they kept their marks, and the new marks avoid them. '
            u'Renumber again when they are released.'.format(locked) if locked else u''),
            title=u'RebarAutomate — Renumber Partition')

    def Partitions_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._open_partitions)

    def _open_partitions(self):
        partitions_window = load_module('partitions_window', os.path.join(_HERE, 'partitions_window.py'))
        dialog = partitions_window.PartitionsWindow(self.doc, {'standard': self.ra_standard})
        if not dialog.rows:
            forms.alert(u'No host carries RebarAutomate bars yet.', title=u'RebarAutomate — Partitions')
            return
        dialog.ShowDialog()
        summary = dialog.summary
        if not summary:
            return
        message = (u'{} partition(s) written; {} bar mark(s) given. {} Rebar element(s) of identical '
                   u'hosts set to Show In Schedule = No.'.format(
                       summary['partitions'], summary['positions'], summary['hidden']))
        if summary['finalized_skipped']:
            message += u'\n{} finalized Rebar element(s) left unchanged.'.format(summary['finalized_skipped'])
        message += (u'\n\nThe template BBS schedule needs the filter '
                    u'"NOSA_Rebar_Show_In_Schedule equals Yes" to leave the copies out.')
        forms.alert(message, title=u'RebarAutomate — Partitions')

    def RefreshBatches_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._refresh_batch_list()

    def SelectBatch_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._select_batch)

    def _select_batch(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            forms.alert(u'Select a batch from the list first.')
            return
        try:
            ids = rebar_batch.RebarBatch.select_batch(self.doc, batch_id)
        except Exception as e:
            forms.alert(u'Could not select batch {}:\n{}'.format(batch_id, e))
            return
        if not ids:
            forms.alert(u'No elements found for batch {} — it may already be deleted.'.format(
                batch_id))
            return
        self.uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
        forms.alert(u'{} element(s) from batch {} selected in the model.'.format(
            len(ids), batch_id))

    def DeleteBatch_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._delete_batch)

    def _delete_batch(self):
        batch_id = self._selected_batch_id()
        if not batch_id:
            forms.alert(u'Select a batch from the list first.')
            return
        confirmed = forms.alert(
            u'Delete every element from batch {}? Elements marked '
            u'"Finalized" are protected and will be skipped.'.format(batch_id),
            title=u'NOSA RebarAutomate — Delete Batch', yes=True, no=True)
        if not confirmed:
            return
        try:
            result = rebar_batch.RebarBatch.delete_batch(self.doc, batch_id)
        except Exception as e:
            forms.alert(u'Delete batch failed:\n{}'.format(e))
            return
        lines = [
            u'{} element(s) deleted.'.format(len(result['deleted'])),
            u'{} element(s) protected (Finalized) and kept.'.format(len(result['protected'])),
        ]
        if result['errors']:
            lines.append(u'{} error(s):'.format(len(result['errors'])))
            lines.extend(result['errors'][:10])
        forms.alert(u'\n'.join(lines))
        self._refresh_batch_list()

    def GenerateSchedule_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        forms.alert(u'Rebar schedule generation is not implemented yet — planned for Phase 5.')

    def Split_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._split_selected)

    def _split_selected(self):
        """T7.7 — cut the selected straight bars to the stock length, laps staggered (T7.6)."""
        errors = []
        stock_mm = self._read_number(self.TxtModifyStockLength.Text, u'Stock length', errors)
        if errors or stock_mm is None or stock_mm < 1000.0:
            forms.alert(u'Enter a stock length of at least 1000 mm.', title=u'RebarAutomate — Split')
            return
        rebars = self._selected_rebars()
        if not rebars:
            forms.alert(u'Select the bars to split in the model first.', title=u'RebarAutomate — Split')
            return
        if not self._ensure_shared_params():
            return
        skipped = []
        jobs = []
        for rebar in rebars:
            rid = get_id_value(rebar.Id)
            if rebar_partitions.is_finalized(rebar):
                skipped.append(u'{}: Finalized'.format(rid))
                continue
            geometry = rebar_modify.straight_set_geometry(rebar)
            if geometry is None:
                skipped.append(u'{}: not a set of straight bars'.format(rid))
                continue
            if geometry['line'].Length * 304.8 <= stock_mm + 1.0:
                skipped.append(u'{}: already within the stock length'.format(rid))
                continue
            host = self.doc.GetElement(rebar.GetHostId())
            dia = rebar_modify.bar_diameter_mm(self.doc, rebar)
            try:
                lap = standards.lap_length_mm(self._host_std(host), dia, False,
                                              wall_rebar.STAGGERED_PCT_LAPPED, True)
            except Exception:
                lap = max(40.0 * dia, 300.0)
            if lap >= stock_mm:
                skipped.append(u'{}: lap {:.0f} mm is not shorter than the stock length'.format(rid, lap))
                continue
            jobs.append((rebar, host, geometry, lap))
        if not jobs:
            forms.alert(u'Nothing to split.\n' + u'\n'.join(skipped[:15]), title=u'RebarAutomate — Split')
            return

        def _generate():
            wrapper = re_engine.RebarWrapper(self.doc)
            created, errs = [], []
            for rebar, host, geometry, lap in jobs:
                bar_type = self.doc.GetElement(rebar.GetTypeId())
                layer = shared_params.read(rebar, u'NOSA_Rebar_Layer', u'') or None
                comment = rebar.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                location = (comment.AsString() if comment else None) or None
                new = []
                for spec in rebar_modify.split_specs(geometry, stock_mm, lap):
                    if spec['count'] > 1:
                        bar = wrapper.create_rebar_set(
                            host, spec['curves'], bar_type, spec['spacing_mm'], spec['array_length_mm'],
                            normal=spec['normal'], transaction_name=u'NOSA — Split Rebar')
                    else:
                        bar = wrapper.create_from_curves(host, spec['curves'], bar_type, normal=spec['normal'],
                                                         transaction_name=u'NOSA — Split Rebar')
                    if bar is None:
                        errs.append(u'{}: {}'.format(get_id_value(rebar.Id), wrapper.last_error))
                        break
                    self._stamp_layer(bar, layer)
                    self._stamp_location(bar, location)
                    new.append(bar)
                else:
                    with nosa_tx.revit_transaction(u'NOSA — Split Rebar (remove original)'):
                        self.doc.Delete(rebar.Id)
                    created.extend(new)
                    continue
                if new:
                    with nosa_tx.revit_transaction(u'NOSA — Split Rebar (undo partial)'):
                        for bar in new:
                            self.doc.Delete(bar.Id)
            return created, {'created': len(created), 'errors': errs, 'split': len(jobs) - len(errs)}

        batch = rebar_batch.RebarBatch(
            self.doc, standard=self.ra_standard, generator_version=self.ra_generator_version,
            standard_code=self.ra_project.get('standard_code', rebar_project.DEFAULT_STANDARD_CODE),
            layers=self._pending_layers, locations=self._pending_locations, mark_prefix=self._partition())
        result = batch.run(_generate)
        lines = [u'{} bar set(s) split into {} set(s).'.format(result.summary.get('split', 0), len(result.created))]
        if skipped:
            lines.append(u'Skipped: ' + u'; '.join(skipped[:10]))
        lines.extend(result.errors[:10])
        self.TxtDetailingStatus.Text = u'\n'.join(lines)
        forms.alert(u'\n'.join(lines), title=u'RebarAutomate — Split')

    def DeleteHostRebars_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._delete_host_rebars)

    def _delete_host_rebars(self):
        """T7.7 — delete the free bars of the selected hosts; Finalized bars stay."""
        hosts = []
        for eid in self.uidoc.Selection.GetElementIds():
            elem = self.doc.GetElement(eid)
            if elem is not None and _is_valid_rebar_host(elem) and not isinstance(elem, DBS.Rebar):
                hosts.append(elem)
        if not hosts:
            forms.alert(u'Select the hosts (columns, beams, walls, floors, foundations, stairs) first.',
                        title=u'RebarAutomate — Delete Host Rebars')
            return
        rebars = rebar_modify.host_rebars(self.doc, hosts)
        kept = [r for r in rebars if rebar_partitions.is_finalized(r)]
        doomed = [r for r in rebars if r not in kept]
        if not doomed:
            forms.alert(u'The selected hosts have no bars to delete ({} Finalized kept).'.format(len(kept)),
                        title=u'RebarAutomate — Delete Host Rebars')
            return
        if not forms.alert(u'Delete {} bar element(s) from {} host(s)? {} Finalized bar(s) are kept.'.format(
                len(doomed), len(hosts), len(kept)), title=u'RebarAutomate — Delete Host Rebars',
                yes=True, no=True):
            return
        with nosa_tx.revit_transaction(u'NOSA — Delete Host Rebars'):
            self.doc.Delete(List[DB.ElementId]([r.Id for r in doomed]))
        msg = u'{} bar element(s) deleted from {} host(s); {} Finalized kept.'.format(len(doomed), len(hosts),
                                                                                     len(kept))
        self.TxtDetailingStatus.Text = msg
        self._refresh_batch_list()

    def ToggleSolids_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._toggle_solids)

    def _toggle_solids(self):
        """T7.7 — selected bars (or every bar in the active 3D view) as solids, or back to wires."""
        view = self.doc.ActiveView
        if not isinstance(view, DB.View3D):
            forms.alert(u'Open a 3D view first: Revit only shows bars as solids in 3D views.',
                        title=u'RebarAutomate — Rebar as Solids')
            return
        rebars = self._selected_rebars() or rebar_modify.view_rebars(self.doc, view)
        if not rebars:
            forms.alert(u'No bars in this view.', title=u'RebarAutomate — Rebar as Solids')
            return
        with nosa_tx.revit_transaction(u'NOSA — Rebar as Solids'):
            shown = rebar_modify.toggle_solids(view, rebars)
        self.TxtDetailingStatus.Text = u'{} bar element(s) shown as {} in "{}".'.format(
            len(rebars), u'solids' if shown else u'wires', element_name(view))

    # ── Phase 11: layers and marks, copies, issues ─────────────────────

    def _init_manage(self):
        self.CmbLayerGroup.Items.Clear()
        for key, label in rebar_manage.LAYER_GROUPS:
            item = SWC.ComboBoxItem()
            item.Content = label
            item.Tag = key
            self.CmbLayerGroup.Items.Add(item)
        self.CmbLayerGroup.SelectedIndex = 0
        self.CmbIssueStatus.Items.Clear()
        for code, label in ((u'P', u'P - Preliminary'), (u'T', u'T - Tender'), (u'C', u'C - Construction')):
            item = SWC.ComboBoxItem()
            item.Content = label
            item.Tag = code
            self.CmbIssueStatus.Items.Add(item)
        self.CmbIssueStatus.SelectedIndex = 2
        self._refresh_drawings()
        self.CmbIssueDrawing.SelectionChanged += self._show_issue_history

    def _manage_status(self, msg):
        self.TxtManageStatus.Text = msg

    def _frozen_selection(self, hosts=None, moving=False):
        """Generating on issued hosts would double their bars (moving them would change an issued drawing): say so and stop."""
        try:
            if hosts is None:
                hosts = [self.doc.GetElement(i) for i in self.uidoc.Selection.GetElementIds()]
            frozen = rebar_manage.frozen_hosts(self.doc, [h for h in hosts if h is not None])
        except Exception:
            return False
        if not frozen:
            return False
        what = (u'Moving their bars would change an issued drawing.\nReopen the drawing for revision in Check & manage first.'
                if moving else u'Reopen their drawing for revision in Check & manage, delete the old bars, then generate again.')
        forms.alert(u'{} element(s) carry issued (Finalized) bars: {}.\n{}'.format(
            len(frozen), u', '.join(str(get_id_value(h.Id)) for h in frozen[:8]), what),
            title=u'RebarAutomate — Issued bars')
        return True

    def _layer_key(self):
        item = self.CmbLayerGroup.SelectedItem
        return getattr(item, 'Tag', None)

    def _view_bars(self, key=None, marks=None, whole_model=False):
        view = self.doc.ActiveView
        bars = rebar_manage.model_rebars(self.doc, None if whole_model else view)
        if key is not None:
            bars = rebar_manage.bars_in_group(bars, key)
        if marks is not None:
            bars = rebar_manage.bars_with_marks(bars, marks)
        return view, bars

    def _temporary(self, action, bars, what):
        view = self.doc.ActiveView
        if not bars:
            self._manage_status(u'No bars of {} in "{}".'.format(what, element_name(view)))
            return
        ids = List[DB.ElementId]([b.Id for b in bars])
        try:
            with nosa_tx.revit_transaction(u'NOSA — Bars by layer or mark'):
                if action == 'isolate':
                    view.IsolateElementsTemporary(ids)
                else:
                    view.HideElementsTemporary(ids)
        except Exception:
            self._manage_status(u'"{}" does not allow a temporary hide or isolate (view template or view type).'.format(
                element_name(view)))
            return
        self._manage_status(u'{} bar element(s) of {} {} in "{}" (temporary).'.format(
            len(bars), what, u'isolated' if action == 'isolate' else u'hidden', element_name(view)))

    def IsolateLayer_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(lambda: self._temporary('isolate', self._view_bars(self._layer_key())[1],
                                                   self.CmbLayerGroup.Text))

    def HideLayer_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(lambda: self._temporary('hide', self._view_bars(self._layer_key())[1],
                                                   self.CmbLayerGroup.Text))

    def SelectLayer_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(lambda: self._select_bars(self._view_bars(self._layer_key())[1],
                                                     self.CmbLayerGroup.Text))

    def _select_bars(self, bars, what):
        self.uidoc.Selection.SetElementIds(List[DB.ElementId]([b.Id for b in bars]))
        self._manage_status(u'{} bar element(s) of {} selected.'.format(len(bars), what))

    def _marks(self):
        marks = rebar_manage.parse_marks(self.TxtMarks.Text)
        if not marks:
            self._manage_status(u'Type one or more bar marks first, e.g. 01, 05.')
        return marks

    def SelectMarks_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        marks = self._marks()
        if marks:
            whole = bool(self.ChkMarksWholeModel.IsChecked)
            self._in_revit(lambda: self._select_bars(self._view_bars(marks=marks, whole_model=whole)[1],
                                                     u'mark(s) ' + u', '.join(marks)))

    def IsolateMarks_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        marks = self._marks()
        if marks:
            self._in_revit(lambda: self._temporary('isolate', self._view_bars(marks=marks)[1],
                                                   u'mark(s) ' + u', '.join(marks)))

    def HideMarks_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        marks = self._marks()
        if marks:
            self._in_revit(lambda: self._temporary('hide', self._view_bars(marks=marks)[1],
                                                   u'mark(s) ' + u', '.join(marks)))

    def _partitions(self):
        wanted = rebar_manage.parse_partitions(self.TxtVisPartitions.Text)
        if not wanted:
            names = rebar_manage.partitions_of(self._view_bars()[1])
            self._manage_status(u'Type one or more partitions first, e.g. S1 or S1*.{}'.format(
                u' In this view: ' + u', '.join(names[:12]) + u'.' if names else u''))
        return wanted

    def IsolatePartitions_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(lambda: self._by_partitions('isolate'))

    def HidePartitions_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(lambda: self._by_partitions('hide'))

    def _by_partitions(self, action):
        wanted = self._partitions()
        if wanted:
            view_bars = self._view_bars()[1]
            bars = rebar_manage.bars_in_partitions(view_bars, wanted)
            if not bars and any(u' ' in w for w in wanted):          # S1 C2 typed with spaces
                wanted = rebar_manage.parse_marks(self.TxtVisPartitions.Text)
                bars = rebar_manage.bars_in_partitions(view_bars, wanted)
            self._temporary(action, bars, u'partition(s) ' + u', '.join(wanted))

    def ResetVisibility_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._reset_visibility)

    def _reset_visibility(self):
        view = self.doc.ActiveView
        with nosa_tx.revit_transaction(u'NOSA — Reset temporary view'):
            view.DisableTemporaryViewMode(DB.TemporaryViewMode.TemporaryHideIsolate)
        self._manage_status(u'"{}" shows every bar again.'.format(element_name(view)))

    def ResolveClashes_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._resolve_clashes)

    def _resolve_clashes(self):
        import joint_apply
        beams = [self.doc.GetElement(i) for i in self.uidoc.Selection.GetElementIds()]
        beams = [b for b in beams if b is not None and b.Category is not None
                 and b.Category.BuiltInCategory == DB.BuiltInCategory.OST_StructuralFraming]
        if not beams:
            self._manage_status(u'Select the reinforced beams to check first.')
            return
        if self._frozen_selection(beams, moving=True):
            return
        rows, unreadable = [], 0
        for beam in beams:
            try:
                rows.extend(joint_apply.analyse(self.doc, beam))
            except Exception:
                unreadable += 1
        note = u' {} beam(s) could not be checked.'.format(unreadable) if unreadable else u''
        if not rows:
            self._manage_status(u'No beam bars of the {} selected beam(s) clash with column bars.{}'.format(len(beams), note))
            return
        if not any(r.get('rule') == u'R1' for r in rows):
            forms.alert(rebar_manage.clash_summary(rows) + u'\n\nNone can be shifted automatically: review them by hand.',
                        title=u'RebarAutomate — Resolve beam and column clashes')
            self._manage_status(u'{} clash(es) need review by hand; nothing to apply.{}'.format(len(rows), note))
            return
        if not forms.alert(rebar_manage.clash_summary(rows) + u'\n\nApply the shifts? The others stay for you to review.',
                           title=u'RebarAutomate — Resolve beam and column clashes', yes=True, no=True):
            self._manage_status(u'{} clash(es) found; nothing changed.'.format(len(rows)))
            return
        errors, log = [], []
        with nosa_tx.revit_transaction(u'NOSA — Resolve beam and column clashes'):
            counts = joint_apply.resolve(self.doc, beams, errors, log)
        failures = [e for e in errors if u'not applied' in e or u'check failed' in e]
        self._manage_status(u'{} shifted, {} left for review, {} failed.{}{}'.format(
            counts['R1'], counts['R3'], counts['failed'], u' ' + failures[-1] if failures else u'', note))

    def SelectUntagged_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._select_untagged)

    def _select_untagged(self):
        view = self.doc.ActiveView
        if view.ViewType in (DB.ViewType.Schedule, DB.ViewType.DrawingSheet, DB.ViewType.Legend,
                             DB.ViewType.ProjectBrowser, DB.ViewType.SystemBrowser,
                             DB.ViewType.Internal, DB.ViewType.Report):
            self._manage_status(u'Open a plan, section or 3D view first: "{}" shows no bars.'.format(element_name(view)))
            return
        bars = rebar_manage.untagged_bars(self.doc, view)
        if not bars:
            self.uidoc.Selection.SetElementIds(List[DB.ElementId]())
            self._manage_status(u'Every NOSA bar shown in "{}" has a tag.'.format(element_name(view)))
            return
        self._select_bars(bars, u'"{}" without a tag'.format(element_name(view)))

    def SelectByParameter_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._select_by_parameter)

    def _select_by_parameter(self):
        parsed = rebar_manage.parse_parameter_filter(self.TxtParamFilter.Text)
        if parsed is None:
            self._manage_status(u'Type a filter such as Partition = S1* or NOSA_Rebar_Layer != stirrup.')
            return
        name, negate, value = parsed
        whole = bool(self.ChkParamWholeModel.IsChecked)
        bars = rebar_manage.bars_with_parameter(
            rebar_manage.model_rebars(self.doc, None if whole else self.doc.ActiveView), name, negate, value)
        self._select_bars(bars, u'{} {} {}'.format(name, u'!=' if negate else u'=', value))

    def MakeCages_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._make_cages)

    def _make_cages(self):
        hosts = [self.doc.GetElement(i) for i in self.uidoc.Selection.GetElementIds()]
        from Autodesk.Revit.DB.Structure import Rebar
        hosts = [h for h in hosts if h is not None and not isinstance(h, Rebar)]
        if not hosts:
            self._manage_status(u'Select the reinforced elements to group into cages first.')
            return
        with nosa_tx.revit_transaction(u'NOSA — Make cages'):
            result = rebar_manage.assemble_cages(self.doc, hosts)
        made, skipped = result['made'], result['skipped']
        unnamed = []
        if made:
            try:
                with nosa_tx.revit_transaction(u'NOSA — Name cages'):
                    unnamed = rebar_manage.name_cages(self.doc, made)
            except Exception:
                unnamed = [m[2] for m in made]                      # the cages exist; only their names are lost
        why = u' Not made: {}.'.format(u'; '.join(u'{} ({})'.format(h, r) for h, r in skipped[:4])) if skipped else u''
        if unnamed:
            why += u' {} cage(s) kept the name Revit gave them.'.format(len(unnamed))
        self._manage_status(u'{} cage(s) made with {} bar(s): {}.{}'.format(
            len(made), sum(m[3] for m in made), u', '.join(m[2] for m in made[:6]) or u'none', why))

    def CheckRequired_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._check_required)

    def _check_required(self):
        import io
        path = forms.pick_file(file_ext='csv', title=u'Required steel (CSV: member; layer; As mm2)')
        if not path:
            return
        try:
            try:
                with io.open(path, encoding='utf-8-sig') as f:
                    text = f.read()
            except UnicodeDecodeError:                      # a CSV saved by Excel in the Windows code page
                with io.open(path, encoding='cp1252') as f:
                    text = f.read()
        except (IOError, OSError) as e:
            self._manage_status(u'The file could not be read: {}.'.format(e))
            return
        required, problems = rebar_manage.parse_required(text)
        if not required:
            self._manage_status(u'No requirements read from the file.{}'.format(
                u' ' + problems[0] if problems else u''))
            return
        provided = rebar_manage.provided_steel(self.doc, sorted(set(r[0] for r in required)))
        results = rebar_manage.check_required(required, provided)
        from pyrevit import script
        text = rebar_manage.required_markdown(results)
        if problems:
            text += u'\n\nNot read:\n\n' + u'\n'.join(u'- ' + rebar_manage._md(p) for p in problems[:20])
        script.get_output().print_md(text)
        short = len([r for r in results if r['status'] != u'OK'])
        self._manage_status(u'{} of {} requirement(s) not met; the table is in the output window.{}'.format(
            short, len(results), u' {} line(s) could not be read.'.format(len(problems)) if problems else u''))

    def FindChangedHosts_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._find_changed_hosts)

    def _record_host_prints(self, hosts):
        """The geometry of these hosts noted, to tell later whether they were edited after being reinforced."""
        every = dict(rebar_project.load(self.doc).get('host_prints') or {})
        stored = dict(every.get(self._prints_key()) or {})
        for host in hosts:
            print_ = rebar_manage.host_print(host)
            if print_ is not None:
                stored[str(get_id_value(host.Id))] = print_
            else:
                stored.pop(str(get_id_value(host.Id)), None)
        every[self._prints_key()] = stored
        rebar_project.save(self.doc, {'host_prints': every})

    def _prints_key(self):
        """The model's own id, so documents that share a title or file name keep separate prints."""
        try:
            return self.doc.ProjectInformation.UniqueId
        except Exception:
            return self.doc.Title

    def _find_changed_hosts(self):
        from System.Collections.Generic import List
        hosts = rebar_manage.reinforced_hosts(self.doc)
        current = dict((str(k), p) for k, p in ((k, rebar_manage.host_print(h)) for k, h in hosts.items())
                       if p is not None)
        stored = (rebar_project.load(self.doc).get('host_prints') or {}).get(self._prints_key()) or {}
        result = rebar_manage.compare_prints(stored, current)
        if result['new']:                    # reinforced before prints were kept: noted now, compared next time
            self._record_host_prints([hosts[int(k)] for k in result['new']])
        if not result['changed']:
            self._manage_status(u'{} reinforced host(s) unchanged since their bars were generated{}.'.format(
                result['same'], u'; {} noted for next time'.format(len(result['new'])) if result['new'] else u''))
            return
        ids = [hosts[int(k)].Id for k in result['changed']]
        self.uidoc.Selection.SetElementIds(List[DB.ElementId](ids))
        self._manage_status(u'{} host(s) edited since their bars were generated, now selected: {}. Delete their bars '
                            u'and generate again to follow the change.'.format(
                                len(ids), u', '.join(result['changed'][:8])))

    def CopyIdentical_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._copy_identical)

    def _copy_identical(self):
        from Autodesk.Revit.DB.Structure import Rebar, RebarHostData
        chosen = [self.doc.GetElement(i) for i in self.uidoc.Selection.GetElementIds()]
        hosts = [e for e in chosen if e is not None and not isinstance(e, Rebar)
                 and RebarHostData.GetRebarHostData(e) is not None]
        if len(hosts) != 1:
            forms.alert(u'Select one reinforced member (and nothing else) to copy its bars from.',
                        title=u'RebarAutomate — Copy to identical members')
            return
        source = hosts[0]
        targets = rebar_manage.identical_members(self.doc, source)
        if not targets:
            self._manage_status(u'No member of the same type and size without bars was found.')
            return
        if not forms.alert(u'Copy the bars of {} to {} identical member(s) ({})?'.format(
                get_id_value(source.Id), len(targets),
                u', '.join(str(get_id_value(t.Id)) for t in targets[:10]) + (u' ...' if len(targets) > 10 else u'')),
                title=u'RebarAutomate — Copy to identical members', yes=True, no=True):
            return
        with nosa_tx.revit_transaction(u'NOSA — Copy bars to identical members'):
            report = rebar_manage.copy_bars(self.doc, source, targets)
        msg = u'{} bar element(s) copied to {} member(s). Run Partitions... to schedule them once with No. of mbrs.'.format(
            report['bars'], report['members'])
        if report['errors']:
            msg += u'\n' + u'\n'.join(report['errors'][:6])
        self._manage_status(msg)
        self._refresh_batch_list()
        if report['targets'] and forms.alert(
                u'Create the views, tags and sheets of the {} copied member(s) too?'.format(len(report['targets'])),
                title=u'RebarAutomate — Copy to identical members', yes=True, no=True):
            self._draw_copied(report['targets'])

    def _draw_copied(self, targets):
        """The copied members selected and drawn with the Create Views settings: their views, tags and sheets."""
        import drawing_registry
        from System.Collections.Generic import List
        kinds = sorted(set(rebar_views.host_kind(t) for t in targets if rebar_views.host_kind(t)))
        if self.ChkViewsSheets.IsChecked == True and drawing_registry.own_views(self.doc, kinds):
            if not forms.alert(u'Drawings of this kind already exist. Drawing the copies updates (or regenerates) '
                               u'them, and the views of members that are not among the copies may be replaced. '
                               u'Continue?', title=u'RebarAutomate — Copy to identical members', yes=True, no=True):
                return
        previous = list(self.uidoc.Selection.GetElementIds())
        try:
            self.uidoc.Selection.SetElementIds(List[DB.ElementId]([t.Id for t in targets]))
            self._create_views()
        finally:
            self.uidoc.Selection.SetElementIds(List[DB.ElementId](previous))

    def _refresh_drawings(self):
        current = self._issue_drawing()
        self.CmbIssueDrawing.Items.Clear()
        try:
            found = rebar_manage.drawings(self.doc)
        except Exception:
            found = []
        for drawing in found:
            self.CmbIssueDrawing.Items.Add(drawing)
        if found:
            self.CmbIssueDrawing.SelectedIndex = found.index(current) if current in found else 0
        self._show_issue_history()

    def RefreshDrawings_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._refresh_drawings()

    def _issue_drawing(self):
        item = self.CmbIssueDrawing.SelectedItem
        return unicode(item) if item is not None else None

    def _show_issue_history(self, sender=None, args=None):
        drawing = self._issue_drawing()
        issues = (rebar_project.load(self.doc).get('issues') or {}).get(drawing, []) if drawing else []
        self.TxtIssueHistory.Text = rebar_manage.history_text(issues)

    def IssueDrawing_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._issue)

    def _issue(self):
        import datetime
        drawing = self._issue_drawing()
        if not drawing:
            self._manage_status(u'No drawing carries NOSA bars yet: create the drawings first.')
            return
        status = getattr(self.CmbIssueStatus.SelectedItem, 'Tag', u'C')
        project = rebar_project.load(self.doc)
        last = ((project.get('issues') or {}).get(drawing) or [{}])[-1].get('revision', u'')
        if not forms.alert(u'Issue drawing {} as revision {} ({})? Its bars are frozen until it is reopened.'.format(
                drawing, rebar_manage.next_revision(last), status),
                title=u'RebarAutomate — Issue drawing', yes=True, no=True):
            return
        with nosa_tx.revit_transaction(u'NOSA — Issue drawing'):
            entry = rebar_manage.issue(self.doc, drawing, status, datetime.date.today().isoformat(), project)
        rebar_project.save(self.doc, {'issues': project['issues']})
        self._show_issue_history()
        self._manage_status(u'{} issued as revision {} ({}): {} mark(s) frozen, {} schedule sheet(s) updated.{}'.format(
            drawing, entry['revision'], status, len(entry['bars']), entry['sheets'],
            u' Changes: ' + u'; '.join(entry['changes']) if entry['changes'] else u''))

    def CompareRevisions_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        drawing = self._issue_drawing()
        issues = (rebar_project.load(self.doc).get('issues') or {}).get(drawing, []) if drawing else []
        revisions = rebar_manage.revisions_of(issues)
        if len(revisions) < 2:
            self._manage_status(u'Compare needs two issues of the drawing: issue it again after revising.')
            return
        if len(revisions) == 2:
            chosen = revisions
        else:
            chosen = forms.SelectFromList.show(revisions, multiselect=True, title=u'RebarAutomate — Compare revisions',
                                               button_name=u'Compare')
            if not chosen or len(chosen) != 2:
                return
        chosen = sorted(chosen, key=revisions.index)
        comparison = rebar_manage.compare_revisions(issues, chosen[0], chosen[1])
        from pyrevit import script
        script.get_output().print_md(rebar_manage.comparison_markdown(drawing, comparison))
        self._manage_status(u'{}: revision {} compared with {} in the output window.'.format(
            drawing, chosen[0], chosen[1]))

    def ReopenDrawing_Click(self, sender, args):
        if getattr(self, '_is_loaded', False):
            self._in_revit(self._reopen)

    def _reopen(self):
        drawing = self._issue_drawing()
        if not drawing:
            return
        with nosa_tx.revit_transaction(u'NOSA — Reopen drawing'):
            n = rebar_manage.reopen(self.doc, drawing)
        self._manage_status(u'{}: {} bar element(s) unfrozen for revision; issue it again when done.'.format(drawing, n))

    # ── Detailing (Phase F6) ─────────────────────────────────────────────

    def _populate_detailing_combos(self):
        """Fill CmbRebarTagType / CmbMraType from families loaded in the project."""
        # Rebar tag types
        self.CmbRebarTagType.Items.Clear()
        tag_types = []
        try:
            tag_types = rebar_detailing.list_rebar_tag_types(self.doc)
        except Exception:
            tag_types = []
        if not tag_types:
            item = SWC.ComboBoxItem()
            item.Content = u'(no rebar tag types loaded)'
            item.IsEnabled = False
            self.CmbRebarTagType.Items.Add(item)
        else:
            # IronPython: do NOT use lambda t: t.Name — free-var lookup
            # raises NameError: Name.
            for tt in sorted(tag_types, key=element_name):
                item = SWC.ComboBoxItem()
                item.Content = element_name(tt)
                item.Tag = tt.Id
                self.CmbRebarTagType.Items.Add(item)
            self.CmbRebarTagType.SelectedIndex = 0

        # Multi-rebar annotation types
        self.CmbMraType.Items.Clear()
        mra_types = []
        try:
            mra_types = rebar_detailing.list_mra_types(self.doc)
        except Exception:
            mra_types = []
        if not mra_types:
            item = SWC.ComboBoxItem()
            item.Content = u'(no multi-rebar annotation types loaded)'
            item.IsEnabled = False
            self.CmbMraType.Items.Add(item)
        else:
            for mt in sorted(mra_types, key=element_name):
                item = SWC.ComboBoxItem()
                item.Content = element_name(mt)
                item.Tag = mt.Id
                self.CmbMraType.Items.Add(item)
            self.CmbMraType.SelectedIndex = 0

    def _refresh_content_status(self):
        """Warn on the Detailing card when a NOSA family is missing or out of date (T4.3)."""
        try:
            self._content_report = rebar_content.check(self.doc)
            lines = rebar_content.status_lines(self._content_report)
        except Exception as e:
            self._content_report = []
            lines = [u'Could not read data/content_manifest.json: {}'.format(e)]
        self.TxtContentStatus.Text = u'\n'.join(lines)

    def LoadContent_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._load_content)

    def _load_content(self):
        report = rebar_content.check(self.doc)
        with nosa_tx.revit_transaction(u'NOSA — Load NOSA Families'):
            loaded, skipped = rebar_content.load_packaged(self.doc, report)
        self._populate_detailing_combos()
        self._refresh_content_status()
        lines = [u'{} family(ies) loaded: {}'.format(len(loaded), u', '.join(loaded) or u'none')]
        if skipped:
            lines.append(u'Not found in the extension content folder: {}'.format(u', '.join(skipped)))
        forms.alert(u'\n'.join(lines), title=u'RebarAutomate — NOSA Families')

    def _combo_selected_element_id(self, combo):
        selected = combo.SelectedItem
        if selected is None:
            return None
        return getattr(selected, 'Tag', None)

    def _selected_rebars(self):
        """Rebars currently selected in the model (OST_Rebar only)."""
        rebars = []
        try:
            for eid in self.uidoc.Selection.GetElementIds():
                elem = self.doc.GetElement(eid)
                if elem is None:
                    continue
                try:
                    if elem.Category and get_id_value(elem.Category.Id) == get_id_value(
                            DB.ElementId(DB.BuiltInCategory.OST_Rebar)):
                        rebars.append(elem)
                except Exception:
                    continue
        except Exception:
            log_swallowed(_LOG, u'RebarAutomateWindow._selected_rebars')
        return rebars

    def _selected_detail_hosts(self):
        """Footings / floors / columns currently selected (for detail sections)."""
        hosts = []
        allowed = set([_cat_id('OST_StructuralFoundation'), _cat_id('OST_Floors'), _cat_id('OST_StructuralColumns')])
        try:
            for eid in self.uidoc.Selection.GetElementIds():
                elem = self.doc.GetElement(eid)
                if elem is None or elem.Category is None:
                    continue
                try:
                    if get_id_value(elem.Category.Id) in allowed:
                        hosts.append(elem)
                except Exception:
                    continue
        except Exception:
            log_swallowed(_LOG, u'RebarAutomateWindow._selected_detail_hosts')
        return hosts

    def CreateViews_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._create_views)

    def _create_views(self):
        """T7.3 — the views, tags and sheets of every selected reinforced element."""
        hosts = []
        for eid in self.uidoc.Selection.GetElementIds():
            elem = self.doc.GetElement(eid)
            if rebar_views.host_kind(elem) and rebar_views.host_rebars(elem):
                hosts.append(elem)
        if not hosts:
            forms.alert(u'Select reinforced columns, beams, foundations, slabs, walls or stairs first.',
                        title=u'NOSA — Create Views')
            return
        beams = [h for h in hosts if rebar_views.host_kind(h) == 'beam']
        columns = [h for h in hosts if rebar_views.host_kind(h) == 'column']
        groups = []
        for h in hosts:
            kind = rebar_views.host_kind(h)
            if kind not in ('beam', 'column'):
                groups.append([h])
            elif kind == 'column' and h is columns[0]:
                groups += rebar_views.column_stacks(columns)      # one elevation a stack (user 2026-10-25)
        groups += beam_rebar.group_beam_lines(beams) if beams else []
        import drawing_registry
        kinds = sorted(set(rebar_views.host_kind(g[0]) for g in groups))
        mode = None
        if self.ChkViewsSheets.IsChecked == True and drawing_registry.own_views(self.doc, kinds):
            mode = self._drawing_mode()
            if mode is None:
                return
        existing = [s.SheetNumber for s in DB.FilteredElementCollector(self.doc).OfClass(DB.ViewSheet)]
        numbers = view_plan.next_sheet_numbers(existing, 10 * len(groups) + 5)
        views = sheets = tags = 0
        errors = []
        update_text = u''
        self.SetLoading(True, u'Updating drawings…' if mode == drawing_registry.UPDATE else u'Creating views…')
        try:
            if self.ChkViewsSheets.IsChecked == True:
                # T9.7: the elements of one kind share a drawing (consultancy practice, user 2026-10-11)
                # T12.9: drawings made before are updated (the user's changes kept) or regenerated on their own
                # sheets, all in one undoable step
                group = DB.TransactionGroup(self.doc, u'NOSA — {} drawings'.format(
                    u'Update' if mode == drawing_registry.UPDATE else u'Create'))
                group.Start()
                try:
                    updater = drawing_registry.Updater(self.doc, mode or drawing_registry.REGENERATE)
                    with nosa_tx.revit_transaction(u'NOSA — Drawings made before'):
                        updater.prepare(kinds)
                    numbers = updater.free(numbers)
                    reports = [rebar_views.build_drawings(
                        self.doc, groups, re_engine, rebar_detailing, view_plan, numbers, beam_rebar=beam_rebar,
                        stair_host=stair_host, tag=self.ChkViewsTags.IsChecked == True, updater=updater)]
                    with nosa_tx.revit_transaction(u'NOSA — Drawings recorded'):
                        log = updater.finish(reports[0])
                    if mode is not None:
                        update_text = drawing_registry.summary(log)
                    group.Assimilate()
                except Exception:
                    group.RollBack()
                    rebar_views.REUSE_SHEETS = {}
                    rebar_views.UPDATE = None
                    raise
            else:
                reports = [rebar_views.build_element_views(
                    self.doc, group, re_engine, rebar_detailing, view_plan, numbers,
                    beam_rebar=beam_rebar, stair_host=stair_host, place_on_sheets=False,
                    tag=self.ChkViewsTags.IsChecked == True) for group in groups]
            reviews = []
            for report in reports:
                views += len(report['views'])
                sheets += len(report['sheets'])
                tags += report['tags']
                errors.extend(report['errors'])
                if report.get('review'):
                    reviews.append(report['review']['text'])
        finally:
            self.SetLoading(False)
        msg = u'{} view(s), {} sheet(s) and {} tag(s) created for {} element(s).'.format(
            views, sheets, tags, len(groups))
        if update_text:
            msg += u'\n\n' + update_text
        if reviews:
            # T12.8: the automatic review of the drawings just made, their warnings grouped
            msg += u'\n\n' + u'\n'.join(reviews)
        elif errors:
            import review
            msg += u'\n\n' + review.issue_text(errors)
        self.TxtDetailingStatus.Text = msg
        forms.alert(msg, title=u'NOSA — Create Views')

    def _drawing_mode(self):
        """T12.9: drawings already made of these members - updated (default) or regenerated; None to cancel."""
        import drawing_registry
        preset = getattr(self, 'drawing_mode', None)
        if preset in (drawing_registry.UPDATE, drawing_registry.REGENERATE):
            return preset
        update = u'Update drawings (keep my changes)'
        regenerate = u'Regenerate drawings (replace them)'
        choice = forms.CommandSwitchWindow.show(
            [update, regenerate],
            message=u'These members already have drawings. Update keeps moved views and calling-ups, your own '
                    u'annotations, crops and scales; Regenerate draws them again from scratch on the same sheets.')
        if choice == update:
            return drawing_registry.UPDATE
        if choice == regenerate:
            return drawing_registry.REGENERATE
        return None

    def AutoTag_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._auto_tag)

    def _auto_tag(self):
        rebars = self._selected_rebars()
        if not rebars:
            forms.alert(u'Select one or more rebar elements in the model first.',
                        title=u'NOSA — Auto Tag')
            return

        view = self.doc.ActiveView
        if view is None or getattr(view, 'IsTemplate', False):
            forms.alert(u'Switch to a model view (not a template) before tagging.',
                        title=u'NOSA — Auto Tag')
            return

        tag_type_id = rebar_detailing.tag_type_for_view(
            self.doc, view, self._combo_selected_element_id(self.CmbRebarTagType))
        try:
            with nosa_tx.revit_transaction(u'NOSA — Auto Tag Rebar'):
                tags, errors = rebar_detailing.create_rebar_tags_smart(
                    self.doc, view, rebars,
                    use_param_offsets=True,
                    tag_type_id=tag_type_id,
                    add_leader=False)
                moved = rebar_detailing.resolve_tag_overlaps(self.doc, view, tags)
        except Exception as e:
            forms.alert(u'Auto Tag failed:\n{}'.format(e), title=u'NOSA — Auto Tag')
            return

        msg = u'Created {} tag(s) for {} selected rebar(s); {} moved clear of other tags.'.format(
            len(tags), len(rebars), moved)
        if errors:
            msg += u'\n\n{} warning(s):\n{}'.format(
                len(errors), u'\n'.join(errors[:8]))
        self.TxtDetailingStatus.Text = msg
        forms.alert(msg, title=u'NOSA — Auto Tag')

    def AutoMRA_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._auto_mra)

    def _auto_mra(self):
        rebars = self._selected_rebars()
        if len(rebars) < 1:
            forms.alert(
                u'Select one or more rebar elements (typically a parallel set) '
                u'in the model first.',
                title=u'NOSA — Auto MRA')
            return

        view = self.doc.ActiveView
        if view is None or getattr(view, 'IsTemplate', False):
            forms.alert(u'Switch to a model view (not a template) before creating an MRA.',
                        title=u'NOSA — Auto MRA')
            return

        mra_type_id = self._combo_selected_element_id(self.CmbMraType)
        mra_type = self.doc.GetElement(mra_type_id) if mra_type_id else None
        if mra_type is None:
            forms.alert(
                u'No Multi-Rebar Annotation type is available in this project.\n'
                u'Load a Multi-Rebar Annotation family first (Project Browser → '
                u'Families → Annotation Symbols → Multi-Rebar Annotations).',
                title=u'NOSA — Auto MRA')
            return

        try:
            with nosa_tx.revit_transaction(u'NOSA — Auto Multi-Rebar Annotation'):
                mra = rebar_detailing.create_multi_rebar_annotation(
                    self.doc, view, rebars, mra_type=mra_type, dim_offset_mm=300.0)
        except Exception as e:
            forms.alert(u'Auto MRA failed:\n{}'.format(e), title=u'NOSA — Auto MRA')
            return

        if mra is None:
            msg = (u'Could not create Multi-Rebar Annotation for {} selected bar(s).\n'
                   u'Check that they are the same category, roughly parallel, and '
                   u'visible in the active view.'.format(len(rebars)))
            self.TxtDetailingStatus.Text = msg
            forms.alert(msg, title=u'NOSA — Auto MRA')
            return

        msg = u'Multi-Rebar Annotation created for {} bar(s).'.format(len(rebars))
        self.TxtDetailingStatus.Text = msg
        forms.alert(msg, title=u'NOSA — Auto MRA')

    def AutoSections_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._auto_sections)

    def _auto_sections(self):
        hosts = self._selected_detail_hosts()
        if not hosts:
            forms.alert(
                u'Select one or more footings, floors, or columns in the model first.',
                title=u'NOSA — Auto Sections')
            return

        created = 0
        errors = []
        try:
            with nosa_tx.revit_transaction(u'NOSA — Auto Detail Sections'):
                for host in hosts:
                    sections, host_errors = rebar_detailing.create_orthogonal_detail_sections(
                        self.doc, host)
                    created += len(sections)
                    for err in host_errors:
                        errors.append(u'{}: {}'.format(get_id_value(host.Id), err))
        except Exception as e:
            forms.alert(u'Auto Sections failed:\n{}'.format(e),
                        title=u'NOSA — Auto Sections')
            return

        msg = u'Created {} detail section(s) for {} host(s).'.format(created, len(hosts))
        if errors:
            msg += u'\n\n{} warning(s):\n{}'.format(
                len(errors), u'\n'.join(errors[:8]))
        self.TxtDetailingStatus.Text = msg
        forms.alert(msg, title=u'NOSA — Auto Sections')


    def BarSchedules_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._create_bar_schedules)

    def _create_bar_schedules(self):
        """T8.33/T8.34 — A4 bar schedules per drawing (IStructE SMDSC 4th ed. 4.5.1)."""
        import bar_schedules
        try:
            bar_schedules.bind(self.doc)
        except Exception as e:
            forms.alert(u'The bar schedule sheet parameters could not be added:\n{}'.format(e),
                        title=u'NOSA — Bar Schedules')
            return
        with nosa_tx.revit_transaction(u'NOSA — A4 Bar Schedules'):
            report = bar_schedules.create(self.doc)
        if not report['schedules'] and not report['errors']:
            msg = (u'No bar has a drawing yet: run Create Views (with sheets) on the reinforced '
                   u'elements first, then create their schedules.')
        else:
            msg = u'{} bar schedule(s): {}.\n{} new A4 sheet(s) in the {} series.'.format(
                len(report['schedules']), u', '.join(report['schedules']),
                len(report['new_sheets']), bar_schedules.SHEET_SERIES)
        if report['errors']:
            import review
            msg += u'\n\n' + review.issue_text(report['errors'])
        self.TxtScheduleSummary.Text = msg
        forms.alert(msg, title=u'NOSA — Bar Schedules')

    def RebarHub_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._open_rebar_hub)

    def _open_rebar_hub(self):
        """T8.6 — the former Rebar Hub, opened in Revit's API context (it renumbers marks)."""
        from nosa_utils.base_window import launch_nosa_window
        hub_lib = os.path.join(_HERE, 'rebar_hub')
        if hub_lib not in sys.path:
            sys.path.insert(0, hub_lib)
        hub = load_module('rebarhub_ui', os.path.join(hub_lib, 'ui.py'))
        launch_nosa_window(hub.RebarHubWindow, self.doc, self.uidoc)

    def RebarQA_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._open_rebar_qa)

    def TypeSchedules_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._type_schedules)

    def _type_schedules(self):
        """T8.54 — SMDSC 4th ed. 4.1.1 / 6.4.4 / 6.7.4 tabular method: column and base schedules by type."""
        import tabular_schedules
        from pyrevit import forms
        try:
            tabular_schedules.bind(self.doc)
            with nosa_tx.revit_transaction(u'NOSA — Column and Base Schedules'):
                n_cols, n_bases, n_groups = tabular_schedules.update(self.doc)
                tabular_schedules.ensure_schedules(self.doc)
        except Exception as e:
            forms.alert(u'Column and base schedules not made: {}'.format(e), title=u'RebarAutomate')
            return
        forms.alert(u'{} column(s) and {} base(s) with bars, in {} type(s): see the schedules "{}" and "{}" '
                    u'(IStructE SMDSC 4th ed. 6.4.4 / 6.7.4). Run it again after changing any reinforcement.'.format(
                        n_cols, n_bases, n_groups, tabular_schedules.COLUMN_SCHEDULE,
                        tabular_schedules.BASE_SCHEDULE), title=u'RebarAutomate')

    def Robustness_Click(self, sender, args):
        if not getattr(self, '_is_loaded', False):
            return
        self._in_revit(self._open_robustness)

    def _open_robustness(self):
        """T8.50 — the QA Hub's robustness ties window (SMDSC 4th ed. 5.1.10)."""
        from nosa_utils.base_window import launch_nosa_window
        path = os.path.join(_HERE, '..', '..', '..', 'Structures.panel', 'QAHub.pushbutton', 'lib', 'robustness',
                            'ui.py')
        mod = load_module('robustness_ui', os.path.abspath(path))
        launch_nosa_window(mod.RobustnessWindow, self.doc)

    def _open_rebar_qa(self):
        """T8.48 — the QA Hub's Rebar QA window (SMDSC 4th ed. 4.4 / 4.6 checks), shared with the hub."""
        from nosa_utils.base_window import launch_nosa_window
        path = os.path.join(_HERE, '..', '..', '..', 'Structures.panel', 'QAHub.pushbutton', 'lib', 'rebar_qa',
                            'ui.py')
        qa = load_module('rebarqa_ui', os.path.abspath(path))
        launch_nosa_window(qa.RebarQAWindow, self.doc)


_OWN = set(globals())
