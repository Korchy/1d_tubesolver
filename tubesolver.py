# Nikita Akimov
# interplanety@interplanety.org
#
# GitHub
#    https://github.com/Korchy/1d_tubesolver

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator, Panel, Scene
from bpy.utils import register_class, unregister_class
from mathutils import Vector

bl_info = {
    "name": "1D Tubesolver",
    "description": "Automatically retop tube-like objects by curves",
    "author": "Nikita Akimov, Paul Kotelevets",
    "version": (1, 0, 1),
    "blender": (2, 79, 0),
    "location": "View3D > Tool panel > 1D > Tubesolver",
    "doc_url": "https://github.com/Korchy/1d_tubesolver",
    "tracker_url": "https://github.com/Korchy/1d_tubesolver",
    "category": "All"
}


# MAIN CLASS

class Tubesolver:

    @classmethod
    def solve(cls, context, simplify_threshold=0.2, simplify_mode='POLY', negative_guideline=False):
        # try to solve (retop) tube-like object
        # current mode
        mode = context.active_object.mode
        if context.active_object.mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        # object world matrix
        obj_world_matrix = context.active_object.matrix_world.copy()
        # use bmesh
        bm = bmesh.new()
        bm.from_mesh(context.active_object.data)
        bm.verts.ensure_lookup_table()
        # selection
        selected_vertices = [_vertex for _vertex in bm.verts if _vertex.select]
        # get 3 points
        # 2 separated selected vertices
        v0, v1 = [_vertex for _vertex in selected_vertices if
                  len([_edge for _edge in _vertex.link_edges if _edge.select]) == 0]
        # 1 vertex - corner vertex from selected guideline, most closes to any of v0 or v1
        possible_v3 = [_vertex for _vertex in selected_vertices if
                       len([_edge for _edge in _vertex.link_edges if _edge.select]) == 1]
        v2 = min(possible_v3, key=lambda _vertex: (obj_world_matrix * v0.co - obj_world_matrix * _vertex.co).length)
        # we have all 3 points
        if v0 and v1 and v2:
            # get radius of the circle, built by this 3 points
            circle_center, circle_radius = cls._circle_by_3_points(
                v0=obj_world_matrix * v0.co,
                v1=obj_world_matrix * v1.co,
                v2=obj_world_matrix * v2.co
            )
            # get guideline vertices
            guideline_vertices = [_vertex for _vertex in selected_vertices if
                                  len([_edge for _edge in _vertex.link_edges if _edge.select]) > 0]
            if negative_guideline:
                # shift guideline vertices by their normals on radius
                for _vertex in guideline_vertices:
                    _vertex.co += circle_radius * _vertex.normal.normalized()
                # copy guideline vertices and edges to another object
                selected_edges = [_edge for _edge in bm.edges if _edge.select]
                negative_guideline_geom = cls._copy_geometry_to_separate_mesh(
                    context=context,
                    obj_world_matrix=obj_world_matrix,
                    edges=selected_edges,
                    name='negative_guideline'
                )
                # return vertices co's back
                for _vertex in guideline_vertices:
                    _vertex.co -= circle_radius * _vertex.normal.normalized()
            # shift guideline vertices by their normals on -radius
            for _vertex in guideline_vertices:
                _vertex.co += -circle_radius * _vertex.normal.normalized()
            # copy guideline vertices and edges to another object
            selected_edges = [_edge for _edge in bm.edges if _edge.select]
            new_guideline = cls._copy_geometry_to_separate_mesh(
                context=context,
                obj_world_matrix=obj_world_matrix,
                edges=selected_edges,
                name='guideline'
            )
            # switch new object
            context.active_object.select = False
            new_guideline.select = True
            context.scene.objects.active = new_guideline
            # convert new guideline to curve
            bpy.ops.object.convert(target='CURVE')
            if simplify_threshold > 0.0:
                # simplify with "Add Curve: Simplify Curves" base add-on
                # activate the add-on if it is not active
                if 'curve_simplify' not in bpy.context.user_preferences.addons:
                    bpy.ops.wm.addon_enable(module='curve_simplify')
                # simplify; in EDIT mode to return curve back to 3D mode
                bpy.ops.object.mode_set(mode='EDIT')
                # bpy.ops.curve.simplify(mode='CURVATURE', output=simplify_mode, error=simplify_threshold, degreeOut=3, keepShort=False)
                bpy.ops.curve.simplify(output=simplify_mode, error=simplify_threshold, degreeOut=3, keepShort=False)
                context.active_object.data.dimensions = '3D'
                context.object.data.fill_mode = 'FULL'
                context.object.data.bevel_depth = circle_radius
                context.object.data.bevel_resolution = 2
                bpy.ops.object.mode_set(mode='OBJECT')
                # remove previous guideline
                bpy.data.objects.remove(new_guideline, do_unlink=True)
        # save changed data to mesh
        # bm.to_mesh(context.active_object.data)
        bm.free()
        # return mode back
        # bpy.ops.object.mode_set(mode=mode)

    @staticmethod
    def _copy_geometry_to_separate_mesh(context, obj_world_matrix, edges, name):
        # copy geometry to separate mesh by edges
        # get vertices coordinates
        vertices = list(set(_vert for _edge in edges for _vert in _edge.verts))
        coordinates = [obj_world_matrix * _vertex.co for _vertex in vertices]
        # get vertices indices for edges
        vmap = dict()
        for i, vert in enumerate(vertices):
            vmap[vert.index] = i
        edges_idx = []
        for edge in edges:
            edges_idx.append([vmap[_vert.index] for _vert in edge.verts])
        # create new mesh data
        me = bpy.data.meshes.new(name=name)
        me.from_pydata(coordinates, edges_idx, [])
        # add new mesh to new scene object
        obj = bpy.data.objects.new(name, me)
        context.scene.objects.link(obj)
        return obj

    @staticmethod
    def _circle_by_3_points(v0: Vector, v1: Vector, v2: Vector):
        # get circle from 3 points (coordinates in global space)
        #   return circle center coordinates and radius length
        vv1 = v1 - v0
        vv2 = v2 - v0

        def _dot(_v1, _v2):
            return _v1.x * _v2.x + _v1.y * _v2.y + _v1.z * _v2.z

        v1v1 = _dot(vv1, vv1)
        v2v2 = _dot(vv2, vv2)
        v1v2 = _dot(vv1, vv2)
        base = 0.5 / (v1v1 * v2v2 - v1v2 * v1v2)
        k1 = base * v2v2 * (v1v1 - v1v2)
        k2 = base * v1v1 * (v2v2 - v1v2)
        center = v0 + vv1 * k1 + vv2 * k2
        radius = (center - v0).length
        return center, radius

    @classmethod
    def ui(cls, layout, context):
        # ui panels
        box = layout.box()
        col = box.column(align=True)
        col.label(text="Select:")
        col.label(text="Guide line on all tube")
        col.label(text="And 2 points on its cut")
        op = box.operator(
            operator='tubesolver.solve',
            icon='NDOF_TURN'
        )
        op.simplify_threshold = context.scene.tubesolver_prop_simplify_threshold
        op.simplify_mode = context.scene.tubesolver_prop_simplify_mode
        op.negative_guideline = context.scene.tubesolver_prop_negative_guideline
        box.prop(
            data=context.scene,
            property='tubesolver_prop_simplify_threshold'
        )
        box.prop(
            data=context.scene,
            property='tubesolver_prop_simplify_mode'
        )
        box.prop(
            data=context.scene,
            property='tubesolver_prop_negative_guideline'
        )


# OPERATORS

class Tubesolver_OT_solve(Operator):
    bl_idname = 'tubesolver.solve'
    bl_label = 'Tubesolver'
    bl_options = {'REGISTER', 'UNDO'}

    simplify_threshold = FloatProperty(
        name='Simplify Threshold',
        default=0.2,
        min=0
    )
    simplify_mode = EnumProperty(
        name='Simplify Mode',
        items=[
            ('NURBS', 'NURBS', 'NURBS', '', 0),
            ('BEZIER', 'BEZIER', 'BEZIER', '', 1),
            ('POLY', 'POLY', 'POLY', '', 2)
        ],
        default='POLY'
    )
    negative_guideline = BoolProperty(
        name='Negative Guideline',
        default=False
    )

    def execute(self, context):
        Tubesolver.solve(
            context=context,
            simplify_threshold=self.simplify_threshold,
            simplify_mode=self.simplify_mode,
            negative_guideline=self.negative_guideline
        )
        return {'FINISHED'}


# PANELS

class Tubesolver_PT_panel(Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'TOOLS'
    bl_label = 'Tubesolver'
    bl_category = '1D'

    def draw(self, context):
        Tubesolver.ui(
            layout=self.layout,
            context=context
        )


# REGISTER

def register(ui=True):
    register_class(Tubesolver_OT_solve)
    if ui:
        register_class(Tubesolver_PT_panel)
    Scene.tubesolver_prop_simplify_threshold = FloatProperty(
        name='Simplify Threshold',
        default=0.2,
        min=0
    )
    Scene.tubesolver_prop_simplify_mode = EnumProperty(
        name='Simplify Mode',
        items=[
            ('NURBS', 'NURBS', 'NURBS', '', 0),
            ('BEZIER', 'BEZIER', 'BEZIER', '', 1),
            ('POLY', 'POLY', 'POLY', '', 2)
        ],
        default='POLY'
    )
    Scene.tubesolver_prop_negative_guideline = BoolProperty(
        name='Negative Guideline',
        default=False
    )

def unregister(ui=True):
    if ui:
        unregister_class(Tubesolver_PT_panel)
    unregister_class(Tubesolver_OT_solve)
    del Scene.tubesolver_prop_negative_guideline
    del Scene.tubesolver_prop_simplify_threshold


if __name__ == "__main__":
    register()
