import Quill from "quill";
import "@/shared/smartTags/QuillSmartInline";
import "@/shared/smartTags/QuillSmartTag";

import $ from "$";

import SmartTagModal from "@/shared/smartTags/QuillSmartTagModal";
import SmartTagContainer from "@/shared/smartTags/SmartTagContainer";

import "quill/dist/quill.snow.css";

const toolbarOptions = {
        container: [
            [{header: [false, 1, 2, 3, 4]}],
            ["bold", "italic", "underline", "strike"],
            [{script: "sub"}, {script: "super"}],
            [{color: []}, {background: []}],
            ["link", {list: "ordered"}, {list: "bullet"}, "blockquote"],
            ["smartTag", "smartInline"],
            ["clean"],
        ],
        handlers: {
            smartTag(value) {
                let sel = this.quill.getSelection();
                if (sel === null || sel.length === 0) {
                    window.alert("Select text to add a smart-tag.");
                    return;
                }
                this.quill.smartTagModal.showModal("smartTag", sel, value);
            },
            smartInline(value) {
                let sel = this.quill.getSelection();
                if (sel === null || sel.length === 0) {
                    window.alert("Select text to add an inline smart-tag.");
                    return;
                }
                this.quill.smartTagModal.showModal("smartInline", sel, value);
            },
        },
    },
    formatSmartTagButtons = function (q) {
        var tb = q.getModule("toolbar");
        $(tb.container).find(".ql-smartTag").append('<i class="fa fa-tag">');
        $(tb.container).find(".ql-smartInline").append('<i class="fa fa-sticky-note">');
        q.smartTagModal = new SmartTagModal(q, $("#smartTagModal"));
    },
    hideSmartTagButtons = function (q) {
        var tb = q.getModule("toolbar");
        $(tb.container).find(".ql-smartTag").hide();
        $(tb.container).find(".ql-smartInline").hide();
    },
    createEditor = function (el, showHawcTools) {
        let editor = document.createElement("div"),
            textarea = $(el),
            q;

        textarea.hide().before(editor);

        q = new Quill(editor, {modules: {toolbar: toolbarOptions}, theme: "snow"});

        if (showHawcTools) {
            q.stc = new SmartTagContainer($(q.container).find(".ql-editor"));
            formatSmartTagButtons(q);
        } else {
            hideSmartTagButtons(q);
        }

        q.clipboard.dangerouslyPasteHTML(textarea.val());
        q.on("text-change", function (_delta, _oldDelta, _source) {
            textarea.val(q.getSemanticHTML());
        });
        textarea.data("_quill", q);

        if (q.stc) {
            q.stc.enableModals();
        }
    };

export default function () {
    const focusedItem = $(":focus"),
        modal = $("#smartTagModal"),
        showHawcTools = modal.length === 1;

    this.each(function () {
        createEditor(this, showHawcTools);
    });

    // restore original focus
    $(focusedItem).focus();
}

export {toolbarOptions};
