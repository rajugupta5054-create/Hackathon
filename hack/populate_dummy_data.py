from app import app, db, User, Part, blockchain
import bcrypt
import datetime
import json

with app.app_context():
    # Create tables
    db.create_all()
    
    # Create dummy CAD files
    cad_parts = [
        {"part_name": "Engine Block v1", "file_name": "engine_block_v1.stl"},
        {"part_name": "Gear Assembly", "file_name": "gear_assembly.step"},
        {"part_name": "Housing Component", "file_name": "housing_component.obj"},
    ]
    
    for part in cad_parts:
        existing = Part.query.filter_by(part_name=part["part_name"], stage="CAD").first()
        if not existing:
            timestamp = str(datetime.datetime.now())
            hash_value = "dummy_hash_" + part["file_name"]
            
            new_part = Part(
                part_name=part["part_name"],
                stage="CAD",
                performed_by="Engineer Demo",
                updated_by="Engineer Demo",
                timestamp=timestamp,
                hash_value=hash_value,
                file_name=part["file_name"]
            )
            db.session.add(new_part)
            
            # Add to blockchain
            blockchain_data = {
                "part_name": part["part_name"],
                "stage": "CAD",
                "performed_by": "Engineer Demo",
                "timestamp": timestamp,
                "file_name": part["file_name"],
                "hash": hash_value
            }
            blockchain.add_block(json.dumps(blockchain_data), transaction_type="CAD")
    
    # Create dummy BUILD files
    build_parts = [
        {"part_name": "Engine Block v1", "file_name": "engine_block_build.gcode"},
        {"part_name": "Gear Assembly", "file_name": "gear_assembly_build.nc"},
        {"part_name": "Housing Component", "file_name": "housing_build.cnc"},
    ]
    
    for part in build_parts:
        existing = Part.query.filter_by(part_name=part["part_name"], stage="BUILD").first()
        if not existing:
            timestamp = str(datetime.datetime.now())
            hash_value = "dummy_hash_" + part["file_name"]
            
            new_part = Part(
                part_name=part["part_name"],
                stage="BUILD",
                performed_by="Operator Demo",
                updated_by="Operator Demo",
                timestamp=timestamp,
                hash_value=hash_value,
                file_name=part["file_name"]
            )
            db.session.add(new_part)
            
            # Add to blockchain
            blockchain_data = {
                "part_name": part["part_name"],
                "stage": "BUILD",
                "performed_by": "Operator Demo",
                "timestamp": timestamp,
                "file_name": part["file_name"],
                "hash": hash_value
            }
            blockchain.add_block(json.dumps(blockchain_data), transaction_type="BUILD")
    
    # Create dummy INSPECTION files
    inspection_parts = [
        {"part_name": "Engine Block v1", "file_name": "engine_inspection_report.pdf"},
        {"part_name": "Gear Assembly", "file_name": "gear_inspection_report.pdf"},
        {"part_name": "Housing Component", "file_name": "housing_inspection_report.pdf"},
    ]
    
    for part in inspection_parts:
        existing = Part.query.filter_by(part_name=part["part_name"], stage="INSPECTION").first()
        if not existing:
            timestamp = str(datetime.datetime.now())
            hash_value = "dummy_hash_" + part["file_name"]
            
            new_part = Part(
                part_name=part["part_name"],
                stage="INSPECTION",
                performed_by="Inspector Demo",
                updated_by="Inspector Demo",
                timestamp=timestamp,
                hash_value=hash_value,
                file_name=part["file_name"]
            )
            db.session.add(new_part)
            
            # Add to blockchain
            blockchain_data = {
                "part_name": part["part_name"],
                "stage": "INSPECTION",
                "performed_by": "Inspector Demo",
                "timestamp": timestamp,
                "file_name": part["file_name"],
                "hash": hash_value
            }
            blockchain.add_block(json.dumps(blockchain_data), transaction_type="INSPECTION")
    
    db.session.commit()
    print("✅ Dummy data populated successfully!")
    print(f"✅ Blockchain now has {len(blockchain.chain)} blocks")
